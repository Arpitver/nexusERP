let activeReportType = 'sales';

function renderReports() {
    const container = document.getElementById('app-content');

    const reportCards = [
        { id: 'sales', title: 'Sales & Revenue Report', desc: 'Complete ledger of invoices, tax collected, and payment status.', icon: 'trending-up', color: 'indigo' },
        { id: 'stock', title: 'Inventory Valuation Report', desc: 'Current stock counts, retail value, cost basis, and low-stock flags.', icon: 'package', color: 'amber' },
        { id: 'attendance', title: 'Staff Attendance Sheet', desc: 'Daily check-in/out timestamps and department presence breakdown.', icon: 'users', color: 'emerald' },
        { id: 'appointments', title: 'Appointments Schedule Log', desc: 'Client consultations, assigned hosts, and completion metrics.', icon: 'calendar', color: 'purple' }
    ];

    container.innerHTML = `
        <div class="space-y-6 animate-fade-in">
            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                ${reportCards.map(r => `
                    <div onclick="selectReport('${r.id}')" class="cursor-pointer bg-white p-5 rounded-xl border-2 transition-all ${activeReportType === r.id ? 'border-indigo-600 shadow-md' : 'border-slate-200 hover:border-slate-300'}">
                        <div class="w-10 h-10 rounded-lg bg-${r.color}-50 text-${r.color}-600 flex items-center justify-center mb-3">
                            <i data-lucide="${r.icon}" class="w-5 h-5"></i>
                        </div>
                        <h4 class="font-bold text-slate-800 text-sm">${r.title}</h4>
                        <p class="text-xs text-slate-500 mt-1">${r.desc}</p>
                    </div>
                `).join('')}
            </div>

            <div class="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
                <div class="px-6 py-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-4">
                    <div>
                        <h3 class="text-base font-semibold text-slate-800 capitalize">${activeReportType} Report Preview</h3>
                        <p class="text-xs text-slate-500">Generated live from current ERP database</p>
                    </div>
                    <div class="flex gap-2">
                        <button onclick="exportReportCSV('${activeReportType}')" class="bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded-lg text-xs font-medium flex items-center gap-1.5 shadow-xs">
                            <i data-lucide="download" class="w-4 h-4"></i> Download CSV (Excel)
                        </button>
                        <button onclick="window.print()" class="bg-slate-800 hover:bg-slate-900 text-white px-4 py-2 rounded-lg text-xs font-medium flex items-center gap-1.5">
                            <i data-lucide="printer" class="w-4 h-4"></i> Print Report
                        </button>
                    </div>
                </div>

                <div id="printable-invoice" class="overflow-x-auto p-6">
                    ${buildReportTableHTML(activeReportType)}
                </div>
            </div>
        </div>
    `;
    lucide.createIcons();
}

function selectReport(type) {
    activeReportType = type;
    renderReports();
}

function buildReportTableHTML(type) {
    if (type === 'sales') {
        const rows = store.state.invoices;
        const sum = rows.reduce((s, r) => s + r.total, 0);
        return `
            <table class="w-full text-left text-sm border-collapse">
                <thead><tr class="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th class="py-3 px-4">Invoice ID</th><th class="py-3 px-4">Date</th><th class="py-3 px-4">Customer</th><th class="py-3 px-4 text-right">Subtotal</th><th class="py-3 px-4 text-right">Tax</th><th class="py-3 px-4 text-right">Total</th><th class="py-3 px-4">Status</th>
                </tr></thead>
                <tbody class="divide-y divide-slate-200">
                    ${rows.map(r => `<tr>
                        <td class="py-2.5 px-4 font-medium">${r.id}</td><td class="py-2.5 px-4">${r.date}</td><td class="py-2.5 px-4">${r.customer}</td>
                        <td class="py-2.5 px-4 text-right">$${r.subtotal.toFixed(2)}</td><td class="py-2.5 px-4 text-right">$${r.tax.toFixed(2)}</td>
                        <td class="py-2.5 px-4 text-right font-bold">$${r.total.toFixed(2)}</td><td class="py-2.5 px-4">${r.status}</td>
                    </tr>`).join('')}
                </tbody>
                <tfoot><tr class="bg-slate-50 font-bold border-t-2 border-slate-300">
                    <td colspan="5" class="py-3 px-4 text-right">Total Gross Sales:</td><td class="py-3 px-4 text-right text-indigo-600">$${sum.toFixed(2)}</td><td></td>
                </tr></tfoot>
            </table>`;
    }
    if (type === 'stock') {
        const rows = store.state.products;
        const totalVal = rows.reduce((s, p) => s + p.price * p.stock, 0);
        return `
            <table class="w-full text-left text-sm border-collapse">
                <thead><tr class="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th class="py-3 px-4">SKU</th><th class="py-3 px-4">Product</th><th class="py-3 px-4">Category</th><th class="py-3 px-4 text-center">Qty</th><th class="py-3 px-4 text-right">Unit Price</th><th class="py-3 px-4 text-right">Total Value</th>
                </tr></thead>
                <tbody class="divide-y divide-slate-200">
                    ${rows.map(p => `<tr>
                        <td class="py-2.5 px-4 font-mono text-xs">${p.sku}</td><td class="py-2.5 px-4 font-medium">${p.name}</td><td class="py-2.5 px-4">${p.category}</td>
                        <td class="py-2.5 px-4 text-center">${p.stock}</td><td class="py-2.5 px-4 text-right">$${p.price.toFixed(2)}</td><td class="py-2.5 px-4 text-right font-bold">$${(p.price * p.stock).toFixed(2)}</td>
                    </tr>`).join('')}
                </tbody>
                <tfoot><tr class="bg-slate-50 font-bold border-t-2 border-slate-300">
                    <td colspan="5" class="py-3 px-4 text-right">Total Inventory Valuation:</td><td class="py-3 px-4 text-right text-indigo-600">$${totalVal.toFixed(2)}</td>
                </tr></tfoot>
            </table>`;
    }
    if (type === 'attendance') {
        const rows = store.state.staff;
        return `
            <table class="w-full text-left text-sm border-collapse">
                <thead><tr class="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th class="py-3 px-4">ID</th><th class="py-3 px-4">Name</th><th class="py-3 px-4">Role</th><th class="py-3 px-4">Dept</th><th class="py-3 px-4">Check-In</th><th class="py-3 px-4">Check-Out</th><th class="py-3 px-4">Status</th>
                </tr></thead>
                <tbody class="divide-y divide-slate-200">
                    ${rows.map(s => `<tr>
                        <td class="py-2.5 px-4">${s.id}</td><td class="py-2.5 px-4 font-medium">${s.name}</td><td class="py-2.5 px-4">${s.role}</td>
                        <td class="py-2.5 px-4">${s.department}</td><td class="py-2.5 px-4">${s.checkIn}</td><td class="py-2.5 px-4">${s.checkOut}</td><td class="py-2.5 px-4 font-semibold">${s.status}</td>
                    </tr>`).join('')}
                </tbody>
            </table>`;
    }
    if (type === 'appointments') {
        const rows = store.state.appointments;
        return `
            <table class="w-full text-left text-sm border-collapse">
                <thead><tr class="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th class="py-3 px-4">ID</th><th class="py-3 px-4">Date & Time</th><th class="py-3 px-4">Client</th><th class="py-3 px-4">Service</th><th class="py-3 px-4">Host</th><th class="py-3 px-4">Status</th>
                </tr></thead>
                <tbody class="divide-y divide-slate-200">
                    ${rows.map(a => `<tr>
                        <td class="py-2.5 px-4">${a.id}</td><td class="py-2.5 px-4">${a.date} ${a.time}</td><td class="py-2.5 px-4 font-medium">${a.client}</td>
                        <td class="py-2.5 px-4">${a.service}</td><td class="py-2.5 px-4">${a.staff}</td><td class="py-2.5 px-4">${a.status}</td>
                    </tr>`).join('')}
                </tbody>
            </table>`;
    }
}

function exportReportCSV(type) {
    let csvLines = [];
    if (type === 'sales') {
        csvLines.push(['Invoice ID', 'Date', 'Customer', 'Subtotal', 'Tax', 'Total', 'Status'].join(','));
        store.state.invoices.forEach(r => csvLines.push([r.id, r.date, `"${r.customer}"`, r.subtotal.toFixed(2), r.tax.toFixed(2), r.total.toFixed(2), r.status].join(',')));
    } else if (type === 'stock') {
        csvLines.push(['SKU', 'Product Name', 'Category', 'Stock Qty', 'Unit Price', 'Total Value'].join(','));
        store.state.products.forEach(p => csvLines.push([p.sku, `"${p.name}"`, p.category, p.stock, p.price.toFixed(2), (p.price * p.stock).toFixed(2)].join(',')));
    } else if (type === 'attendance') {
        csvLines.push(['Employee ID', 'Name', 'Role', 'Department', 'Check-In', 'Check-Out', 'Status'].join(','));
        store.state.staff.forEach(s => csvLines.push([s.id, `"${s.name}"`, `"${s.role}"`, s.department, s.checkIn, s.checkOut, s.status].join(',')));
    } else if (type === 'appointments') {
        csvLines.push(['ID', 'Date', 'Time', 'Client', 'Service', 'Staff', 'Status'].join(','));
        store.state.appointments.forEach(a => csvLines.push([a.id, a.date, a.time, `"${a.client}"`, `"${a.service}"`, `"${a.staff}"`, a.status].join(',')));
    }

    const blob = new Blob([csvLines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `NexusERP_${type}_report_${new Date().toISOString().split('T')[0]}.csv`;
    link.click();
    URL.revokeObjectURL(url);
    showToast(`Downloaded ${type} CSV report!`, 'success');
}
