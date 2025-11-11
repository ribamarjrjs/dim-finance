// Controle do Sidebar
document.addEventListener('DOMContentLoaded', function() {
    const sidebar = document.getElementById('sidebar');
    const menuToggle = document.getElementById('menuToggle');
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebarToggleIcon = document.getElementById('sidebarToggleIcon');
    const sidebarOverlay = document.getElementById('sidebarOverlay');
    const mainContent = document.getElementById('mainContent');

    if (!sidebar) return;

    function collapseSidebar() {
        sidebar.classList.add('collapsed');
        if (mainContent) {
            mainContent.classList.add('sidebar-collapsed');
        }
        if (sidebarToggleIcon) {
            sidebarToggleIcon.classList.remove('bi-chevron-left');
            sidebarToggleIcon.classList.add('bi-chevron-right');
        }
        localStorage.setItem('sidebarCollapsed', 'true');
    }

    function expandSidebar() {
        sidebar.classList.remove('collapsed');
        if (mainContent) {
            mainContent.classList.remove('sidebar-collapsed');
        }
        if (sidebarToggleIcon) {
            sidebarToggleIcon.classList.remove('bi-chevron-right');
            sidebarToggleIcon.classList.add('bi-chevron-left');
        }
        localStorage.setItem('sidebarCollapsed', 'false');
    }

    // Carregar estado do sidebar do localStorage
    const savedState = localStorage.getItem('sidebarCollapsed');
    const isCollapsed = savedState === 'true';

    // Aplicar estado salvo apenas no desktop
    if (window.innerWidth > 768) {
        if (isCollapsed) {
            collapseSidebar();
        } else {
            expandSidebar();
        }
    }

    function toggleSidebar() {
        if (window.innerWidth <= 768) {
            // No mobile, apenas abrir/fechar
            if (sidebar.classList.contains('open')) {
                closeSidebar();
            } else {
                openSidebar();
            }
        } else {
            // No desktop, recolher/expandir
            if (sidebar.classList.contains('collapsed')) {
                expandSidebar();
            } else {
                collapseSidebar();
            }
        }
    }

    function openSidebar() {
        sidebar.classList.add('open');
        if (sidebarOverlay) {
            sidebarOverlay.style.display = 'block';
        }
        document.body.style.overflow = 'hidden';
    }

    function closeSidebar() {
        sidebar.classList.remove('open');
        if (sidebarOverlay) {
            sidebarOverlay.style.display = 'none';
        }
        document.body.style.overflow = '';
    }

    // Toggle do sidebar (recolher/expandir no desktop, abrir/fechar no mobile)
    if (sidebarToggle) {
        sidebarToggle.addEventListener('click', function(e) {
            e.stopPropagation();
            if (window.innerWidth > 768) {
                toggleSidebar();
            } else {
                closeSidebar();
            }
        });
    }

    // Menu toggle para mobile
    if (menuToggle) {
        menuToggle.addEventListener('click', openSidebar);
    }

    if (sidebarOverlay) {
        sidebarOverlay.addEventListener('click', closeSidebar);
    }

    // Fechar sidebar ao clicar em um link (mobile)
    const sidebarLinks = document.querySelectorAll('.sidebar-menu a');
    sidebarLinks.forEach(link => {
        link.addEventListener('click', function() {
            if (window.innerWidth <= 768) {
                closeSidebar();
            }
        });
    });

    // Ajustar sidebar ao redimensionar
    window.addEventListener('resize', function() {
        if (window.innerWidth > 768) {
            // Desktop: aplicar estado salvo
            closeSidebar();
            const savedState = localStorage.getItem('sidebarCollapsed');
            if (savedState === 'true') {
                collapseSidebar();
            } else {
                expandSidebar();
            }
        } else {
            // Mobile: sempre expandido quando aberto
            if (sidebar.classList.contains('collapsed')) {
                sidebar.classList.remove('collapsed');
            }
            if (mainContent && mainContent.classList.contains('sidebar-collapsed')) {
                mainContent.classList.remove('sidebar-collapsed');
            }
        }
    });

    // Destacar item ativo do menu baseado na URL
    const currentPath = window.location.pathname;
    sidebarLinks.forEach(link => {
        try {
            const linkPath = new URL(link.href).pathname;
            // Remover classe active de todos os links primeiro
            link.classList.remove('active');
            
            // Verificar se é a página atual
            if (currentPath === linkPath) {
                link.classList.add('active');
            } else if (currentPath === '/' && linkPath === '/') {
                link.classList.add('active');
            } else if (currentPath.startsWith('/extrato')) {
                // Para rotas de extrato, verificar se o link corresponde
                if (linkPath === '/extrato' && currentPath === '/extrato') {
                    link.classList.add('active');
                } else if (linkPath === '/extrato/receitas' && currentPath === '/extrato/receitas') {
                    link.classList.add('active');
                } else if (linkPath === '/extrato/despesas' && currentPath === '/extrato/despesas') {
                    link.classList.add('active');
                }
            } else if (currentPath === '/contas_pagar' && linkPath === '/contas_pagar') {
                link.classList.add('active');
            } else if (currentPath === '/valores_receber' && linkPath === '/valores_receber') {
                link.classList.add('active');
            } else if (currentPath === '/perfil' && linkPath === '/perfil') {
                link.classList.add('active');
            }
        } catch (e) {
            // Se houver erro ao criar URL, usar comparação simples
            if (link.getAttribute('href') === currentPath) {
                link.classList.add('active');
            }
        }
    });
});

