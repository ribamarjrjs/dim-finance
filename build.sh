#!/usr/bin/env bash
# exit on error
set -o errexit

# Instala as dependências do projeto
pip install -r requirements.txt

# Executa a função para criar/atualizar as tabelas do banco de dados
python -c "from app import app, atualizar_banco_dados; atualizar_banco_dados()"