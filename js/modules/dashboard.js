let salesChartInstance = null;
let categoryChartInstance = null;
let currentTimeframe = 'monthly';

function renderDashboard() {
    const container = document.getElementById('app-content');
    const invoices = store.state.invoices;
    const products = store.state.products;
    const staff = store.state.staff;
    const appointments = store.state.appointments;

    const totalRevenue = invoices.reduce((sum, inv) => sum + inv.total, 0);
    const paidRevenue = invoices.filter(i => i.status === 'Paid').reduce((sum, inv) => sum + inv.total, 0);
    const lowStockCount = products.filter(p => p.stock <= p.minStock).length;
    const presentStaff = staff.filter(s => s.status === 'Present' || s.status === 'Late').length;
    const todayStr = new Date().toISOString().split('T')[0];
    const todayAppts = appointments.filter(a => a.date === todayStr).length;

    container.innerHTML = `
        <div class="space-y-6 animate-fade-in">
            <!-- Top KPI Cards -->
            <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                <div class="bg-white p-5 rounded-xl border border-slate-200 shadow-xs hover:shadow-md transition-shadow">
                    <div class="flex items-center justify-between">
                        <div>
                            <p class="text-xs font-medium text-slate-500 uppercase">Total Sales Revenue</p>
                            <h3 class="text-2xl font-bold text-slate-800 mt-1">$${totalRevenue.toLocaleString('en-US', {minimumFractionDigits: 2})}</h3>
                        </div>
                        <div class="w-11 h-11 rounded-lg bg-indigo-50 text-indigo-600 flex items-center justify-center">
                            <i data-lucide="dollar-sign" class="w-5 h-5"></i>
                        </div>
                    </div>
                    <p class="text-xs text-emerald-600 font-medium mt-3 flex items-center gap-1">
                        <i data-lucide="trending-up" class="w-3.5 h-3.5"></i> $${paidRevenue.toFixed(2)} collected
                    </p>
                </div>

                <div class="bg-white p-5 rounded-xl border border-slate-200 shadow-xs hover:shadow-md transition-shadow">
                    <div class="flex items-center justify-between">
                        <div>
                            <p class="text-xs font-medium text-slate-500 uppercase">Inventory Alerts</p>
                            <h3 class="text-2xl font-bold text-slate-800 mt-1">${lowStockCount} <span class="text-sm font-normal text-slate-500">Low Items</span></h3>
                        </div>
                        <div class="w-11 h-11 rounded-lg bg-amber-50 text-amber-600 flex items-center justify-center">
                            <i data-lucide="alert-triangle" class="w-5 h-5"></i>
                        </div>
                    </div>
                    <button onclick="navigateTo('stock')" class="text-xs text-indigo-600 hover:underline font-medium mt-3 inline-flex items-center gap-1">
                        Manage Stock <i data-lucide="arrow-right" class="w-3 h-3"></i>
                    </button>
                </div>

                <div class="bg-white p-5 rounded-xl border border-slate-200 shadow-xs hover:shadow-md transition-shadow">
                    <div class="flex items-center justify-between">
                        <div>
                            <p class="text-xs font-medium text-slate-500 uppercase">Staff Active Today</p>
                            <h3 class="text-2xl font-bold text-slate-800 mt-1">${presentStaff} / ${staff.length}</h3>
                        </div>
                        <div class="w-11 h-11 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center">
                            <i data-lucide="user-check" class="w-5 h-5"></i>
                        </div>
                    </div>
                    <button onclick="navigateTo('attendance')" class="text-xs text-indigo-600 hover:underline font-medium mt-3 inline-flex items-center gap-1">
                        View Attendance <i data-lucide="arrow-right" class="w-3 h-3"></i>
                    </button>
                </div>

                <div class="bg-white p-5 rounded-xl border border-slate-200 shadow-xs hover:shadow-md transition-shadow">
                    <div class="flex items-center justify-between">
                        <div>
                            <p class="text-xs font-medium text-slate-500 uppercase">Today's Appointments</p>
                            <h3 class="text-2xl font-bold text-slate-800 mt-1">${todayAppts} <span class="text-sm font-normal text-slate-500">Scheduled</span></h3>
                        </div>
                        <div class="w-11 h-11 rounded-lg bg-purple-50 text-purple-600 flex items-center justify-center">
                            <i data-lucide="calendar" class="w-5 h-5"></i>
                        </div>
                    </div>
                    <button onclick="navigateTo('appointments')" class="text-xs text-indigo-600 hover:underline font-medium mt-3 inline-flex items-center gap-1">
                        Open Schedule <i data-lucide="arrow-right" class="w-3 h-3"></i>
                    </button>
                </div>
            </div>

            <!-- Charts Row -->
            <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <!-- Main Sales Analytics Chart -->
                <div class="lg:col-span-2 bg-white p-6 rounded-xl border border-slate-200 shadow-xs">
                    <div class="flex flex-wrap items-center justify-between gap-4 mb-6">
                        <div>
                            <h3 class="text-base font-semibold text-slate-800">Sales Performance</h3>
                            <p class="text-xs text-slate-500">Filter revenue trends across timeframes</p>
                        </div>
                        <div class="inline-flex rounded-lg bg-slate-100 p-1">
                            ${['daily', 'weekly', 'monthly', 'yearly'].map(tf => `
                                <button onclick="switchSalesTimeframe('${tf}')" 
                                    class="px-3 py-1.5 text-xs font-medium rounded-md capitalize transition-all ${currentTimeframe === tf ? 'bg-white text-indigo-600 shadow-xs' : 'text-slate-600 hover:text-slate-900'}">
                                    ${tf}
                                </button>
                            `).join('')}
                        </div>
                    </div>
                    <div class="h-72">
                        <canvas id="salesChart"></canvas>
                    </div>
                </div>

                <!-- Category Breakdown -->
                <div class="bg-white p-6 rounded-xl border border-slate-200 shadow-xs flex flex-col">
                    <h3 class="text-base font-semibold text-slate-800">Stock Value by Category</h3>
                    <p class="text-xs text-slate-500 mb-4">Current warehouse distribution</p>
                    <div class="flex-1 flex items-center justify-center min-h-[220px]">
                        <canvas id="categoryChart"></canvas>
                    </div>
                </div>
            </div>

            <!-- Recent Invoices Table -->
            <div class="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
                <div class="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
                    <h3 class="text-base font-semibold text-slate-800">Recent Sales Transactions</h3>
                    <button onclick="navigateTo('billing')" class="text-xs font-medium bg-indigo-600 text-white px-3 py-1.5 rounded-lg hover:bg-indigo-700 transition-colors">
                        + New Invoice
                    </button>
                </div>
                <div class="overflow-x-auto">
                    <table class="w-full text-left border-collapse">
                        <thead>
                            <tr class="bg-slate-50 text-slate-500 text-xs uppercase border-b border-slate-200">
                                <th class="py-3 px-6">Invoice ID</th>
                                <th class="py-3 px-6">Customer</th>
                                <th class="py-3 px-6">Date</th>
                                <th class="py-3 px-6">Amount</th>
                                <th class="py-3 px-6">Status</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-200 text-sm">
                            ${invoices.slice(0, 5).map(inv => `
                                <tr class="hover:bg-slate-50">
                                    <td class="py-3.5 px-6 font-medium text-indigo-600">${inv.id}</td>
                                    <td class="py-3.5 px-6 text-slate-800">${inv.customer}</td>
                                    <td class="py-3.5 px-6 text-slate-500">${inv.date}</td>
                                    <td class="py-3.5 px-6 font-semibold text-slate-800">$${inv.total.toFixed(2)}</td>
                                    <td class="py-3.5 px-6">
                                        <span class="px-2.5 py-1 text-xs font-medium rounded-full ${inv.status === 'Paid' ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'}">
                                            ${inv.status}
                                        </span>
                                    </td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    `;

    lucide.createIcons();
    initDashboardCharts();
}

function switchSalesTimeframe(tf) {
    currentTimeframe = tf;
    renderDashboard();
}

function initDashboardCharts() {
    const ctxSales = document.getElementById('salesChart');
    const ctxCat = document.getElementById('categoryChart');
    if (!ctxSales || !ctxCat) return;

    if (salesChartInstance) salesChartInstance.destroy();
    if (categoryChartInstance) categoryChartInstance.destroy();

    const liveTotal = store.state.invoices.reduce((sum, i) => sum + i.total, 0);

    const chartDataMap = {
        daily: {
            labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Today'],
            data: [1200, 1900, 1500, 2200, 2800, 1750, Math.round(liveTotal)]
        },
        weekly: {
            labels: ['Week 1', 'Week 2', 'Week 3', 'Current Week'],
            data: [8400, 9600, 11200, Math.round(liveTotal + 6500)]
        },
        monthly: {
            labels: ['Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
            data: [24500, 28900, 26400, 31200, 35800, Math.round(liveTotal + 34000)]
        },
        yearly: {
            labels: ['2022', '2023', '2024', '2025', '2026 (YTD)'],
            data: [210000, 285000, 340000, 415000, Math.round(liveTotal + 430000)]
        }
    };

    const selected = chartDataMap[currentTimeframe];

    salesChartInstance = new Chart(ctxSales, {
        type: 'line',
        data: {
            labels: selected.labels,
            datasets: [{
                label: 'Revenue ($)',
                data: selected.data,
                borderColor: '#4f46e5',
                backgroundColor: 'rgba(79, 70, 229, 0.1)',
                borderWidth: 2.5,
                fill: true,
                tension: 0.35,
                pointBackgroundColor: '#4f46e5',
                pointRadius: 4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                y: { beginAtZero: true, grid: { color: '#f1f5f9' } },
                x: { grid: { display: false } }
            }
        }
    });

    const catTotals = {};
    store.state.products.forEach(p => {
        catTotals[p.category] = (catTotals[p.category] || 0) + (p.price * p.stock);
    });

    categoryChartInstance = new Chart(ctxCat, {
        type: 'doughnut',
        data: {
            labels: Object.keys(catTotals),
            datasets: [{
                data: Object.values(catTotals),
                backgroundColor: ['#4f46e5', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899'],
                borderWidth: 0
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '68%',
            plugins: {
                legend: { position: 'bottom', labels: { boxWidth: 12, font: { size: 11 } } }
            }
        }
    });
}
