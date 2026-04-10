# consulta-nfse-sp

Baixe o XML para notas de serviço do tipo v2, que não aparecem no Portal Nacional.

---

## Por que isso existe

Porque em 2026 a Prefeitura de São Paulo ainda roda o WebService fiscal em **SOAP 1.1** e **assinaturas SHA-1**.

E o **Portal Nacional NFS-e**, que foi criado exatamente para acabar com essa fragmentação, **não sincroniza com o sistema v2 da Prefeitura de SP** - a maior cidade do país. Então se você emitiu uma nota v2 em São Paulo, o Portal Nacional simplesmente não a exibe. Ela não existe para o portal mas existe para o tomador, que precisa do XML para contabilidade, reembolso, ou auditoria - e não tem como baixar por nenhuma interface normal.

Para baixar o XML de uma nota de serviço que você mesmo emitiu, uma empresa pequena precisa:

1. Comprar um **certificado digital A1** - custo anual, renovação burocrática, emitido por uma cadeia de autoridades credenciadas que cobram bem pelo privilégio
2. Parsear um **blob binário PKCS#12** para extrair chave privada e certificado
3. Construir um **documento XML** seguindo um schema que não mudou desde o governo Lula I
4. **Assinar digitalmente** esse XML com RSA-SHA1 - um algoritmo que toda biblioteca de segurança moderna corretamente bloqueia como depreciado e inseguro - via Enveloped XML Signature, porque aparentemente WS-Security foi o ápice da engenharia humana
5. Empacotar o XML assinado dentro de um **envelope SOAP** como string CDATA
6. Fazer um POST para um endpoint `.asmx` com header SOAPAction - ao menos com **mutual TLS**
7. Parsear a resposta SOAP, extrair outra string XML embutida, decodificar, e finalmente ler os dados

Empresas pequenas - as que não têm uma equipe de engenheiros fiscais - precisam escolher entre horas no suporte com o ERP que não entregam informação sobre o XML, ou implementar na mão. Esse repositório é a opção de implementar na mão uma pequena parte, documentada honestamente.

O código faz um monkey-patch em uma verificação de segurança da biblioteca `signxml` para permitir SHA-1 porque o governo exige esse algo antigo...

---

## O que faz

Envia uma requisição SOAP assinada para `nfews.prefeitura.sp.gov.br` e retorna o XML da NFSe. Só isso. Um endpoint. Uma operação.

---

## Configuração mínima

### Pré-requisitos

- Docker + Docker Compose
- Seu certificado A1 (arquivo `.pfx`) e a senha
- A **Inscrição Municipal do Prestador** e o **CNPJ**

### 1. Popule a pasta `config/`

```
config/
├── 12345.pfx      ← seu arquivo .pfx (renomeie ou ajuste PFX_FILE)
└── pfx_password      ← arquivo de texto com apenas a senha do certificado
```

```bash
mkdir config
cp /caminho/para/seu.pfx config/
echo -n "suasenha" > config/pfx_password
chmod 600 config/pfx_password
```

### 2. Configure o `.env`

```bash
cp .env.example .env
```

```env
AUTH_USER=admin
AUTH_PASS=troque-antes-de-usar     # autenticação básica da interface web
INSCRICAO=                         # inscrição municipal do prestador
CNPJ=                              # CNPJ do prestador (só dígitos)
PFX_FILE=seu-certificado.pfx      # nome do arquivo dentro de config/
```

### 3. Suba

```bash
docker compose up -d
```

Acesse `http://localhost:35959` - informe o número da NF e o código de verificação, baixe o XML.

### Via linha de comando (sem Docker)

```bash
CONFIG_DIR=./config python3 consultar_nfse.py 1234 AAA1AAAA
```

---

## Segurança

- `config/` **nunca é commitado** (ver `.gitignore`)
- A interface web exige HTTP Basic Auth em toda requisição; não exponha para a internet sem TLS na frente (nginx, Caddy, Cloudflare Tunnel, etc.)

---

## Arquivos

| Arquivo | Função |
|---|---|
| `consultar_nfse.py` | Lógica principal - assina, envia, parseia. Também funciona como CLI |
| `app.py` | Interface web Flask com autenticação básica |
| `templates/index.html` | O formulário |
| `Dockerfile` | Definição do container |
| `docker-compose.yml` | Configuração - edite as credenciais aqui |
| `config/` | **Não commitado.** Coloque seu `.pfx` e `pfx_password` aqui |
