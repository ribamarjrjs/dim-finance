# 💰 Dim Finance

Sistema de gestão financeira pessoal desenvolvido em Flask para controle de receitas, despesas, contas a pagar, valores a receber, metas e contas recorrentes.

## 🚀 Funcionalidades

### ✅ Autenticação
- Login e registro de usuários
- Perfil de usuário com foto
- Sessões seguras com expiração

### ✅ Transações
- Cadastro de receitas e despesas
- Categorização de transações
- Edição e exclusão de transações
- Extrato completo com filtros
- Gráficos de evolução financeira

### ✅ Contas a Pagar
- Cadastro de contas a pagar
- Contas recorrentes (mensal, semanal, quinzenal, bimestral, trimestral, semestral, anual)
- Geração automática de contas recorrentes
- Pagamento de contas
- Filtros por status e data

### ✅ Valores a Receber
- Cadastro de valores a receber
- Recebimento de valores
- Filtros por status e data

### ✅ Metas
- Criação de metas de economia
- Acompanhamento de progresso
- Adição de valores às metas
- Data limite opcional

### ✅ Notificações
- Notificações de contas a pagar (próximos 3 dias)
- Notificações de valores a receber (próximos 3 dias)

### ✅ Logging Estruturado
- Sistema de logging completo para produção
- Rotação automática de logs
- Registro de operações importantes
- Monitoramento de erros e segurança

## 🛠️ Tecnologias

- **Python** 3.11+
- **Flask** 3.0.0
- **Flask-SQLAlchemy** 3.1.1
- **Flask-WTF** 1.2.1 (CSRF Protection)
- **Flask-Limiter** 3.5.0 (Rate Limiting)
- **Flask-Mail** 0.9.1 (Email)
- **Flask-Migrate** 4.0.5 (Migrations)
- **SQLite/PostgreSQL** (configurável)
- **Bootstrap** 5.3.3
- **Chart.js** 4.4.0
- **Gunicorn** (para produção)
- **Logging Estruturado** (para produção)

## 📦 Instalação

### Pré-requisitos
- Python 3.11 ou superior
- pip (gerenciador de pacotes Python)

### Passos

1. Clone o repositório:
```bash
git clone https://github.com/seu-usuario/dim-finance.git
cd dim-finance
```

2. Crie um ambiente virtual:
```bash
python -m venv venv
```

3. Ative o ambiente virtual:
```bash
# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

4. Instale as dependências:
```bash
pip install -r requirements.txt
```

5. Crie um arquivo `.env` na raiz do projeto:
```env
SECRET_KEY=sua-chave-secreta-aqui
DATABASE_URL=sqlite:///dimfinance.db
```

6. Execute o aplicativo:
```bash
python app.py
```

7. Acesse no navegador:
```
http://localhost:5000
```

## 🔧 Configuração

### Variáveis de Ambiente

Crie um arquivo `.env` na raiz do projeto com as seguintes variáveis:

```env
SECRET_KEY=sua-chave-secreta-aqui
DATABASE_URL=sqlite:///dimfinance.db
```

### Banco de Dados

Por padrão, o aplicativo usa SQLite. Para usar PostgreSQL:

1. Instale o PostgreSQL
2. Crie um banco de dados
3. Atualize a `DATABASE_URL` no arquivo `.env`:
```env
DATABASE_URL=postgresql://usuario:senha@localhost:5432/dimfinance
```

## 🚀 Deploy

### Render.com

O projeto está configurado para deploy no Render.com. O arquivo `render.yaml` contém a configuração necessária.

1. Faça push do código para um repositório Git
2. No Render.com, crie um novo serviço Web
3. Selecione o repositório
4. Configure as variáveis de ambiente
5. Deploy automático será realizado

### Outras Plataformas

O aplicativo pode ser deployado em qualquer plataforma que suporte Python/Flask:
- Heroku
- Railway
- DigitalOcean
- AWS
- Google Cloud Platform

## 📁 Estrutura do Projeto

```
dim-finance/
├── app.py                 # Aplicação principal
├── requirements.txt       # Dependências do projeto
├── render.yaml           # Configuração para Render.com
├── build.sh              # Script de build para produção
├── .env                  # Variáveis de ambiente (não commitado)
├── .gitignore           # Arquivos ignorados pelo Git
├── static/              # Arquivos estáticos
│   ├── css/
│   ├── js/
│   ├── images/
│   └── uploads/         # Fotos de perfil
├── templates/           # Templates HTML
│   ├── base.html
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── extrato.html
│   ├── contas_pagar.html
│   ├── valores_receber.html
│   ├── metas.html
│   └── perfil.html
└── instance/            # Banco de dados SQLite (não commitado)
```

## 🔐 Segurança

- Senhas são hasheadas usando Werkzeug
- Sessões com expiração automática
- Proteção CSRF (Flask-WTF)
- Rate Limiting (Flask-Limiter)
- Validação de arquivos de upload
- Proteção contra SQL Injection (SQLAlchemy)
- Validação de dados de entrada
- Logging estruturado para auditoria

## 📝 Licença

Este projeto está sob a licença MIT. Veja o arquivo LICENSE para mais detalhes.

## 🤝 Contribuindo

Contribuições são bem-vindas! Sinta-se à vontade para abrir uma issue ou enviar um pull request.

## 📧 Contato

Para dúvidas ou sugestões, entre em contato através do GitHub.

## 🙏 Agradecimentos

- Flask community
- Bootstrap team
- Chart.js team
- Todos os contribuidores


