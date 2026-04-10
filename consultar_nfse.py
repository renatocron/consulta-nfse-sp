#!/usr/bin/env python3
"""
Consulta NFSe na Prefeitura de São Paulo via WebService SOAP.
Retorna o XML completo da nota fiscal de serviço.

Uso: python3 consultar_nfse.py <numero_nfse> <codigo_verificacao>
Exemplo: python3 consultar_nfse.py 8778 NAM3WEGZ

Configuração (via env ou arquivo):
  CONFIG_DIR   - diretório com cert e senha (default: mesmo dir do script)
  PFX_FILE     - nome do arquivo .pfx dentro de CONFIG_DIR (default: 24801704.pfx)
  INSCRICAO    - inscrição do prestador (obrigatório)
  CNPJ         - CNPJ do prestador (obrigatório)
  pfx_password - arquivo dentro de CONFIG_DIR com a senha do certificado
"""
import sys
import os
import tempfile
import requests
from lxml import etree
from signxml import XMLSigner, methods
from cryptography.hazmat.primitives.serialization import pkcs12, Encoding, PrivateFormat, NoEncryption

WSDL_URL = "https://nfews.prefeitura.sp.gov.br/lotenfe.asmx"
SOAP_ACTION = "http://www.prefeitura.sp.gov.br/nfe/ws/consultaNFe"
NS_NFE = "http://www.prefeitura.sp.gov.br/nfe"


def _config_dir():
    return os.environ.get("CONFIG_DIR", os.path.dirname(os.path.abspath(__file__)))


def _pfx_path():
    return os.path.join(_config_dir(), os.environ.get("PFX_FILE", "24801704.pfx"))


def _inscricao():
    val = os.environ.get("INSCRICAO")
    if not val:
        raise RuntimeError("INSCRICAO não definida. Configure no .env ou como variável de ambiente.")
    return val


def _cnpj():
    val = os.environ.get("CNPJ")
    if not val:
        raise RuntimeError("CNPJ não definido. Configure no .env ou como variável de ambiente.")
    return val


def _read_pfx_password():
    pw_file = os.path.join(_config_dir(), "pfx_password")
    if os.path.isfile(pw_file):
        with open(pw_file, "r") as f:
            return f.read().strip().encode()
    pw = os.environ.get("PFX_PASSWORD")
    if pw:
        return pw.encode()
    raise RuntimeError(
        "Senha do certificado não encontrada. "
        "Crie o arquivo pfx_password em CONFIG_DIR ou defina a variável PFX_PASSWORD."
    )


def load_pfx():
    with open(_pfx_path(), "rb") as f:
        pfx_data = f.read()
    return pkcs12.load_key_and_certificates(pfx_data, _read_pfx_password())


def build_pedido_xml(numero, codigo_verificacao):
    """Build the PedidoConsultaNFe XML (unsigned).
    Root element is in the NFe namespace, children are unqualified (no namespace).
    """
    NSMAP = {"p1": NS_NFE}
    root = etree.Element("{%s}PedidoConsultaNFe" % NS_NFE, nsmap=NSMAP)

    cabecalho = etree.SubElement(root, "Cabecalho", Versao="1")
    cpfcnpj_rem = etree.SubElement(cabecalho, "CPFCNPJRemetente")
    cnpj_el = etree.SubElement(cpfcnpj_rem, "CNPJ")
    cnpj_el.text = _cnpj()

    detalhe = etree.SubElement(root, "Detalhe")
    chave_nfe = etree.SubElement(detalhe, "ChaveNFe")

    insc = etree.SubElement(chave_nfe, "InscricaoPrestador")
    insc.text = _inscricao()

    num = etree.SubElement(chave_nfe, "NumeroNFe")
    num.text = str(numero)

    cod = etree.SubElement(chave_nfe, "CodigoVerificacao")
    cod.text = codigo_verificacao

    return root


def sign_xml(xml_element, private_key, certificate):
    """Sign the XML using Enveloped signature (SHA1 required by Prefeitura SP)."""
    orig_check = XMLSigner.check_deprecated_methods
    XMLSigner.check_deprecated_methods = lambda self: None
    try:
        signer = XMLSigner(
            method=methods.enveloped,
            signature_algorithm="rsa-sha1",
            digest_algorithm="sha1",
            c14n_algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315",
        )
    finally:
        XMLSigner.check_deprecated_methods = orig_check
    return signer.sign(xml_element, key=private_key, cert=[certificate])


def build_soap_envelope(signed_xml):
    """Wrap signed XML in SOAP envelope."""
    xml_str = etree.tostring(signed_xml, encoding="unicode")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xmlns:xsd="http://www.w3.org/2001/XMLSchema"
  xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Body>
    <ConsultaNFeRequest xmlns="{NS_NFE}">
      <VersaoSchema>1</VersaoSchema>
      <MensagemXML><![CDATA[{xml_str}]]></MensagemXML>
    </ConsultaNFeRequest>
  </soap:Body>
</soap:Envelope>"""


def extract_retorno(response_text):
    """Extract and decode the RetornoXML from SOAP response."""
    tree = etree.fromstring(response_text.encode("utf-8"))
    ns = {"soap": "http://schemas.xmlsoap.org/soap/envelope/", "nfe": NS_NFE}
    retorno_els = tree.xpath("//nfe:RetornoXML", namespaces=ns)
    if retorno_els:
        retorno_xml = retorno_els[0].text
        if retorno_xml:
            try:
                parsed = etree.fromstring(retorno_xml.encode("utf-8"))
                return etree.tostring(parsed, pretty_print=True, encoding="unicode")
            except Exception:
                return retorno_xml
    return response_text


def consultar(numero, codigo_verificacao):
    """Consulta a NFSe e retorna o XML completo como string."""
    private_key, certificate, _ = load_pfx()

    cert_pem = certificate.public_bytes(Encoding.PEM)
    key_pem = private_key.private_bytes(Encoding.PEM, PrivateFormat.TraditionalOpenSSL, NoEncryption())

    cert_tmp = tempfile.NamedTemporaryFile(suffix=".pem", delete=False)
    key_tmp = tempfile.NamedTemporaryFile(suffix=".pem", delete=False)
    try:
        cert_tmp.write(cert_pem)
        cert_tmp.flush()
        key_tmp.write(key_pem)
        key_tmp.flush()
        cert_tmp.close()
        key_tmp.close()

        pedido = build_pedido_xml(numero, codigo_verificacao)
        signed = sign_xml(pedido, private_key, certificate)
        soap = build_soap_envelope(signed)

        response = requests.post(
            WSDL_URL,
            data=soap.encode("utf-8"),
            headers={
                "Content-Type": "text/xml; charset=utf-8",
                "SOAPAction": SOAP_ACTION,
            },
            cert=(cert_tmp.name, key_tmp.name),
            timeout=30,
        )
        response.raise_for_status()
        return extract_retorno(response.text)
    finally:
        os.unlink(cert_tmp.name)
        os.unlink(key_tmp.name)


def main():
    if len(sys.argv) < 3:
        print(f"Uso: {sys.argv[0]} <numero_nfse> <codigo_verificacao>")
        print(f"Exemplo: {sys.argv[0]} 8778 NAM3WEGZ")
        sys.exit(1)

    numero = sys.argv[1]
    codigo = sys.argv[2]

    print(f"--- Consultando NFSe {numero} (verificação: {codigo}) ---\n")
    print(consultar(numero, codigo))


if __name__ == "__main__":
    main()
