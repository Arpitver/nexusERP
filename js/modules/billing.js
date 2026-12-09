let activeCart = [];

function renderBilling() {
    const container = document.getElementById('app-content');
    const products = store.state.products;
    const invoices = store.state.invoices;

    const subtotal = activeCart.reduce((sum, item) => sum + (item.price * item.qty), 0);
    const tax = subtotal * 0.10;
    const grandTotal = subtotal + tax;

    container.innerHTML = `
        <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 animate-fade-in">
            <!-- Left: Create Invoice / POS Builder -->
            <div class="lg:col-span-7 bg-white rounded-xl border border-slate-200 shadow-xs p-6 space-y-5">
                <div class="flex items-center justify-between border-b border-slate-100 pb-4">
                    <div>
                        <h3 class="text-base font-semibold text-slate-800">Create New Invoice</h3>
                        <p class="text-xs text-slate-500">Select items to bill (automatically deducts inventory)</p>
                    </div>
                    <span class="text-xs font-mono bg-slate-100 px-2.5 py-1 rounded text-slate-600">TAX: 10% GST</span>
                </div>

                <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                        <label class="block text-xs font-medium text-slate-600 mb-1">Customer / Company Name *</label>
                        <input type="text" id="bill-customer" placeholder="e.g. Acme Corp" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:border-indigo-500">
                    </div>
                    <div>
                        <label class="block text-xs font-medium text-slate-600 mb-1">Customer Email</label>
                        <input type="email" id="bill-email" placeholder="billing@company.com" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:border-indigo-500">
                    </div>
                </div>

                <div class="flex gap-2">
                    <select id="bill-product-select" class="flex-1 px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white focus:outline-none focus:border-indigo-500">
                        <option value="">-- Select Product from Stock --</option>
                        ${products.map(p => `
                            <option value="${p.id}" ${p.stock === 0 ? 'disabled' : ''}>
                                ${p.name} ($${p.price.toFixed(2)}) — ${p.stock} in stock
                            </option>
                        `).join('')}
                    </select>
                    <input type="number" id="bill-qty" value="1" min="1" class="w-20 px-3 py-2 text-sm border border-slate-300 rounded-lg text-center">
                    <button onclick="addToCart()" class="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-1">
                        <i data-lucide="plus" class="w-4 h-4"></i> Add
                    </button>
                </div>

                <div class="border border-slate-200 rounded-lg overflow-hidden">
                    <table class="w-full text-left text-sm">
                        <thead class="bg-slate-50 text-xs text-slate-500 uppercase border-b border-slate-200">
                            <tr>
                                <th class="py-2.5 px-4">Item</th>
                                <th class="py-2.5 px-4 text-center">Qty</th>
                                <th class="py-2.5 px-4 text-right">Price</th>
                                <th class="py-2.5 px-4 text-right">Total</th>
                                <th class="py-2.5 px-3"></th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-200">
                            ${activeCart.length === 0 ? `
                                <tr><td colspan="5" class="py-8 text-center text-slate-400 text-xs">No items added to invoice yet.</td></tr>
                            ` : activeCart.map((item, idx) => `
                                <tr>
                                    <td class="py-2.5 px-4 font-medium text-slate-800">${item.name}</td>
                                    <td class="py-2.5 px-4 text-center">${item.qty}</td>
                                    <td class="py-2.5 px-4 text-right">$${item.price.toFixed(2)}</td>
                                    <td class="py-2.5 px-4 text-right font-medium">$${(item.price * item.qty).toFixed(2)}</td>
                                    <td class="py-2.5 px-3 text-right">
                                        <button onclick="removeFromCart(${idx})" class="text-rose-500 hover:text-rose-700">
                                            <i data-lucide="trash-2" class="w-4 h-4"></i>
                                        </button>
                                    </td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>

                <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-2 border-t border-slate-100">
                    <div class="space-y-1 text-sm">
                        <div class="flex justify-between gap-8 text-slate-500"><span>Subtotal:</span> <span>$${subtotal.toFixed(2)}</span></div>
                        <div class="flex justify-between gap-8 text-slate-500"><span>Tax (10%):</span> <span>$${tax.toFixed(2)}</span></div>
                        <div class="flex justify-between gap-8 text-base font-bold text-slate-900"><span>Grand Total:</span> <span>$${grandTotal.toFixed(2)}</span></div>
                    </div>
                    <div class="flex gap-2">
                        <select id="bill-status" class="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white">
                            <option value="Paid">Paid</option>
                            <option value="Pending">Pending</option>
                        </select>
                        <button onclick="generateInvoice()" class="bg-emerald-600 hover:bg-emerald-700 text-white px-5 py-2.5 rounded-lg text-sm font-medium shadow-xs transition-colors flex items-center gap-2">
                            <i data-lucide="check-circle" class="w-4 h-4"></i> Generate Invoice
                        </button>
                    </div>
                </div>
            </div>

            <!-- Right: Invoice History -->
            <div class="lg:col-span-5 bg-white rounded-xl border border-slate-200 shadow-xs flex flex-col">
                <div class="p-5 border-b border-slate-200">
                    <h3 class="text-base font-semibold text-slate-800">Issued Invoices (${invoices.length})</h3>
                    <p class="text-xs text-slate-500">Click any invoice to preview, print, or toggle status</p>
                </div>
                <div class="divide-y divide-slate-200 overflow-y-auto max-h-[540px]">
                    ${invoices.map(inv => `
                        <div class="p-4 hover:bg-slate-50 flex items-center justify-between gap-3">
                            <div>
                                <div class="flex items-center gap-2">
                                    <span class="text-sm font-semibold text-indigo-600">${inv.id}</span>
                                    <span class="text-xs px-2 py-0.5 rounded-full font-medium ${inv.status === 'Paid' ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'}">
                                        ${inv.status}
                                    </span>
                                </div>
                                <p class="text-sm font-medium text-slate-800 mt-0.5">${inv.customer}</p>
                                <p class="text-xs text-slate-400">${inv.date} • ${inv.items.length} item(s)</p>
                            </div>
                            <div class="text-right flex flex-col items-end gap-1.5">
                                <span class="text-sm font-bold text-slate-900">$${inv.total.toFixed(2)}</span>
                                <div class="flex gap-1.5">
                                    ${inv.status === 'Pending' ? `
                                        <button onclick="markInvoicePaid('${inv.id}')" title="Mark Paid" class="p-1.5 text-xs bg-emerald-50 text-emerald-600 hover:bg-emerald-100 rounded">
                                            <i data-lucide="check" class="w-3.5 h-3.5"></i>
                                        </button>
                                    ` : ''}
                                    <button onclick="previewInvoice('${inv.id}')" title="View & Print" class="p-1.5 text-xs bg-slate-100 text-slate-600 hover:bg-slate-200 rounded">
                                        <i data-lucide="printer" class="w-3.5 h-3.5"></i>
                                    </button>
                                </div>
                            </div>
                        </div>
                    `).join('')}
                </div>
            </div>
        </div>
    `;
    lucide.createIcons();
}

function addToCart() {
    const prodId = document.getElementById('bill-product-select').value;
    const qty = parseInt(document.getElementById('bill-qty').value, 10);
    if (!prodId || qty < 1) return showToast('Select a valid product and quantity', 'error');

    const product = store.state.products.find(p => p.id === prodId);
    const existing = activeCart.find(c => c.id === prodId);
    const totalRequested = (existing ? existing.qty : 0) + qty;

    if (totalRequested > product.stock) {
        return showToast(`Only ${product.stock} units available in stock!`, 'error');
    }

    if (existing) {
        existing.qty += qty;
    } else {
        activeCart.push({ id: product.id, name: product.name, price: product.price, qty });
    }
    renderBilling();
}

function removeFromCart(index) {
    activeCart.splice(index, 1);
    renderBilling();
}

function generateInvoice() {
    const customer = document.getElementById('bill-customer').value.trim();
    const email = document.getElementById('bill-email').value.trim() || 'client@example.com';
    const status = document.getElementById('bill-status').value;

    if (!customer) return showToast('Please enter customer name', 'error');
    if (activeCart.length === 0) return showToast('Add at least one item to the invoice', 'error');

    activeCart.forEach(item => {
        const prod = store.state.products.find(p => p.id === item.id);
        if (prod) prod.stock = Math.max(0, prod.stock - item.qty);
    });

    const subtotal = activeCart.reduce((sum, i) => sum + i.price * i.qty, 0);
    const tax = subtotal * 0.10;
    const total = subtotal + tax;

    const newInv = {
        id: `INV-2026-00${store.state.invoices.length + 1}`,
        customer,
        email,
        date: new Date().toISOString().split('T')[0],
        items: [...activeCart],
        subtotal,
        tax,
        total,
        status
    };

    store.state.invoices.unshift(newInv);
    store.save();
    activeCart = [];
    showToast(`Invoice ${newInv.id} created & stock updated!`, 'success');
    renderBilling();
}

function markInvoicePaid(id) {
    const inv = store.state.invoices.find(i => i.id === id);
    if (inv) {
        inv.status = 'Paid';
        store.save();
        showToast(`${id} marked as Paid`, 'success');
        renderBilling();
    }
}

function previewInvoice(id) {
    const inv = store.state.invoices.find(i => i.id === id);
    if (!inv) return;

    openModal(`
        <div id="printable-invoice" class="p-6 space-y-5">
            <div class="flex justify-between items-start border-b border-slate-200 pb-4">
                <div>
                    <h2 class="text-xl font-bold text-slate-900">NexusERP Inc.</h2>
                    <p class="text-xs text-slate-500">Tax Invoice / Official Receipt</p>
                </div>
                <div class="text-right">
                    <span class="text-sm font-bold text-indigo-600">${inv.id}</span>
                    <p class="text-xs text-slate-500">Date: ${inv.date}</p>
                </div>
            </div>
            <div>
                <p class="text-xs uppercase text-slate-400 font-semibold">Billed To</p>
                <p class="text-sm font-bold text-slate-800">${inv.customer}</p>
                <p class="text-xs text-slate-500">${inv.email}</p>
            </div>
            <table class="w-full text-sm border-t border-b border-slate-200">
                <thead>
                    <tr class="text-left text-xs text-slate-500 border-b border-slate-200">
                        <th class="py-2">Description</th>
                        <th class="py-2 text-center">Qty</th>
                        <th class="py-2 text-right">Amount</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-slate-100">
                    ${inv.items.map(item => `
                        <tr>
                            <td class="py-2">${item.name}</td>
                            <td class="py-2 text-center">${item.qty}</td>
                            <td class="py-2 text-right">$${(item.price * item.qty).toFixed(2)}</td>
                        </tr>
                    `).join('')}
                </tbody>
            </table>
            <div class="text-right space-y-1 text-sm">
                <p class="text-slate-500">Subtotal: $${inv.subtotal.toFixed(2)}</p>
                <p class="text-slate-500">Tax (10%): $${inv.tax.toFixed(2)}</p>
                <p class="text-lg font-bold text-slate-900">Total: $${inv.total.toFixed(2)}</p>
            </div>
        </div>
        <div class="bg-slate-50 px-6 py-3 flex justify-end gap-2 border-t border-slate-200">
            <button onclick="closeModal()" class="px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-200 rounded-lg">Close</button>
            <button onclick="window.print()" class="px-4 py-2 text-xs font-medium bg-indigo-600 text-white hover:bg-indigo-700 rounded-lg flex items-center gap-1.5">
                <i data-lucide="printer" class="w-3.5 h-3.5"></i> Print / Save PDF
            </button>
        </div>
    `);
}
