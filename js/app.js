const pageTitles = {
    dashboard: 'Dashboard & Sales Analytics',
    billing: 'Billing, Invoicing & POS',
    stock: 'Stock & Inventory Control',
    appointments: 'Appointment & Meeting Planner',
    attendance: 'Staff Attendance & Roster',
    messaging: 'Internal Team Messaging',
    reports: 'Reports & Data Export Center'
};

function navigateTo(route) {
    document.querySelectorAll('.nav-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.nav === route);
    });

    document.getElementById('page-title').textContent = pageTitles[route] || 'NexusERP';

    const sidebar = document.getElementById('sidebar');
    if (window.innerWidth < 1024) {
        sidebar.classList.add('-translate-x-full');
    }

    switch (route) {
        case 'dashboard': renderDashboard(); break;
        case 'billing': renderBilling(); break;
        case 'stock': renderStock(); break;
        case 'appointments': renderAppointments(); break;
        case 'attendance': renderAttendance(); break;
        case 'messaging': renderMessaging(); break;
        case 'reports': renderReports(); break;
        default: renderDashboard();
    }
}

function updateBadges() {
    const lowStock = store.state.products.filter(p => p.stock <= p.minStock).length;
    const badge = document.getElementById('low-stock-badge');
    if (badge) {
        badge.textContent = lowStock;
        badge.classList.toggle('hidden', lowStock === 0);
    }
}

function openModal(htmlContent) {
    const backdrop = document.getElementById('modal-backdrop');
    const box = document.getElementById('modal-box');
    box.innerHTML = htmlContent;
    backdrop.classList.remove('hidden');
    lucide.createIcons();
}

function closeModal() {
    document.getElementById('modal-backdrop').classList.add('hidden');
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    const colors = {
        success: 'bg-emerald-600 text-white',
        error: 'bg-rose-600 text-white',
        info: 'bg-slate-800 text-white'
    };
    toast.className = `${colors[type] || colors.info} px-4 py-3 rounded-xl shadow-lg text-xs font-medium flex items-center gap-2 animate-fade-in`;
    toast.innerHTML = `<span>${message}</span>`;
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transition = 'opacity 0.3s';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

function resetDemoData() {
    if (confirm('Reset all ERP data back to default sample records?')) {
        store.reset();
        navigateTo('dashboard');
        showToast('Demo data restored to defaults', 'info');
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const sidebar = document.getElementById('sidebar');
    if (window.innerWidth < 1024) sidebar.classList.add('fixed', 'inset-y-0', 'left-0', '-translate-x-full');

    document.getElementById('open-sidebar').addEventListener('click', () => {
        sidebar.classList.remove('-translate-x-full');
    });
    document.getElementById('close-sidebar').addEventListener('click', () => {
        sidebar.classList.add('-translate-x-full');
    });
    document.getElementById('modal-backdrop').addEventListener('click', (e) => {
        if (e.target.id === 'modal-backdrop') closeModal();
    });

    setInterval(() => {
        const el = document.getElementById('live-clock');
        if (el) el.textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    }, 1000);

    updateBadges();
    navigateTo('dashboard');
});
