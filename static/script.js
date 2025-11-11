// Limpar formulário de transação após submissão bem-sucedida
document.addEventListener('DOMContentLoaded', function() {
    // Adicionar confirmação de pagamento para todas as contas a pagar
    const pagarForms = document.querySelectorAll('.pagar-conta-form');
    pagarForms.forEach(function(form) {
        form.addEventListener('submit', function(e) {
            const descricao = this.getAttribute('data-descricao');
            const valor = parseFloat(this.getAttribute('data-valor'));
            if (!confirm(`Confirmar pagamento de "${descricao}" no valor de R$ ${valor.toFixed(2)}?`)) {
                e.preventDefault();
            }
        });
    });

    // Adicionar confirmação de recebimento para todos os valores a receber
    const receberForms = document.querySelectorAll('.receber-valor-form');
    receberForms.forEach(function(form) {
        form.addEventListener('submit', function(e) {
            const descricao = this.getAttribute('data-descricao');
            const valor = parseFloat(this.getAttribute('data-valor'));
            if (!confirm(`Confirmar recebimento de "${descricao}" no valor de R$ ${valor.toFixed(2)}?`)) {
                e.preventDefault();
            }
        });
    });
    // Auto-dismiss alerts após 5 segundos
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(function(alert) {
        setTimeout(function() {
            const bsAlert = new bootstrap.Alert(alert);
            bsAlert.close();
        }, 5000);
    });

    // Limpar e fechar formulário de transação se houver mensagem de sucesso
    const successMessages = document.querySelectorAll('.alert-success');
    if (successMessages.length > 0) {
        const transacaoForm = document.getElementById('formTransacao');
        const formLancamento = document.getElementById('formLancamento');
        if (transacaoForm) {
            // Verificar se a mensagem é sobre transação
            const isTransacaoSuccess = Array.from(successMessages).some(msg => 
                msg.textContent.includes('Receita') || msg.textContent.includes('Despesa')
            );
            if (isTransacaoSuccess) {
                transacaoForm.reset();
                // Fechar o formulário se estiver aberto
                if (formLancamento) {
                    formLancamento.style.display = 'none';
                }
            }
        }
    }

    // Limpar formulário de conta a pagar após fechar o modal com sucesso
    const contaPagarModal = document.getElementById('addContaPagarModal');
    if (contaPagarModal) {
        contaPagarModal.addEventListener('hidden.bs.modal', function() {
            const contaPagarForm = contaPagarModal.querySelector('form');
            if (contaPagarForm) {
                // Verificar se há mensagem de sucesso antes de limpar
                const successMessages = document.querySelectorAll('.alert-success');
                const isContaPagarSuccess = Array.from(successMessages).some(msg => 
                    msg.textContent.includes('Conta a pagar')
                );
                if (isContaPagarSuccess) {
                    contaPagarForm.reset();
                    // Definir data mínima como hoje
                    const dataInput = contaPagarForm.querySelector('input[type="date"]');
                    if (dataInput) {
                        const today = new Date().toISOString().split('T')[0];
                        dataInput.setAttribute('min', today);
                    }
                }
            }
        });
    }

    // Limpar formulário de valor a receber após fechar o modal com sucesso
    const valorReceberModal = document.getElementById('addValorReceberModal');
    if (valorReceberModal) {
        valorReceberModal.addEventListener('hidden.bs.modal', function() {
            const valorReceberForm = valorReceberModal.querySelector('form');
            if (valorReceberForm) {
                // Verificar se há mensagem de sucesso antes de limpar
                const successMessages = document.querySelectorAll('.alert-success');
                const isValorReceberSuccess = Array.from(successMessages).some(msg => 
                    msg.textContent.includes('Valor a receber')
                );
                if (isValorReceberSuccess) {
                    valorReceberForm.reset();
                    // Definir data mínima como hoje
                    const dataInput = valorReceberForm.querySelector('input[type="date"]');
                    if (dataInput) {
                        const today = new Date().toISOString().split('T')[0];
                        dataInput.setAttribute('min', today);
                    }
                }
            }
        });
    }

    // Definir data mínima para inputs de data
    const dataVencimentoInputs = document.querySelectorAll('input[name="data_vencimento"]');
    dataVencimentoInputs.forEach(function(input) {
        const today = new Date().toISOString().split('T')[0];
        input.setAttribute('min', today);
    });

    const dataRecebimentoInputs = document.querySelectorAll('input[name="data_recebimento"]');
    dataRecebimentoInputs.forEach(function(input) {
        const today = new Date().toISOString().split('T')[0];
        input.setAttribute('min', today);
    });

    // Validação de valores positivos
    const valorInputs = document.querySelectorAll('input[type="number"][name="valor"]');
    valorInputs.forEach(function(input) {
        input.addEventListener('input', function() {
            if (this.value < 0) {
                this.setCustomValidity('O valor deve ser maior que zero');
            } else {
                this.setCustomValidity('');
            }
        });
    });
});

// Formatação de valores monetários nos inputs
document.addEventListener('input', function(e) {
    if (e.target.type === 'number' && e.target.name === 'valor') {
        // Garantir que apenas números positivos sejam inseridos
        if (e.target.value < 0) {
            e.target.value = Math.abs(e.target.value);
        }
    }
});
