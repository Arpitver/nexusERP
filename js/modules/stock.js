let stockSearchQuery = '';
let stockFilter = 'all';

function renderStock() {
    const container = document.getElementById('app-content');
    let products = store.state.products;

    if (stockSearchQuery) {
        const q = stockSearchQuery.toLowerCase();
        products = products.filter(p => p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q) || p.category.toLowerCase().includes(q));
    }
    if (stockFilter === 'low') {
        products = products.filter(p => p.stock <= p.minStock);
    }

    const totalValuation = store.state.products.reduce((sum, p) => sum + (p.price * p.stock), 0);

    container.innerHTML = `
        <div class="space-y-6 animate-fade-in">
            <div class="bg-white p-5 rounded-xl border border-slate-200 shadow-xs flex flex-wrap items-center justify-between gap-4">
                <div class="flex flex-wrap items-center gap-3 flex-1">
                    <div class="relative w-full sm:w-64">
                        <i data-lucide="search" class="w-4 h-4 text-slate-400 absolute left-3 top-2.5"></i>
                        <input type="text" value="${stockSearchQuery}" oninput="handleStockSearch(this.value)" placeholder="Search SKU, name, category..." 
                            class="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:border-indigo-500">
                    </div>
                    <select onchange="handleStockFilter(this.value)" class="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white">
                        <option value="all" ${stockFilter === 'all' ? 'selected' : ''}>All Items (${store.state.products.length})</option>
                        <option value="low" ${stockFilter === 'low' ? 'selected' : ''}>Low Stock Alerts</option>
                    </select>
                </div>

                <div class="flex items-center gap-4">
                    <div class="text-right hidden md:block">
                        <p class="text-xs text-slate-500">Total Retail Stock Value</p>
                        <p class="text-base font-bold text-slate-800">$${totalValuation.toLocaleString('en-US', {minimumFractionDigits: 2})}</p>
                    </div>
                    <button onclick="openAddProductModal()" class="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-2 shadow-xs">
                        <i data-lucide="plus" class="w-4 h-4"></i> Add Product
                    </button>
                </div>
            </div>

            <div class="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
                <div class="overflow-x-auto">
                    <table class="w-full text-left border-collapse">
                        <thead>
                            <tr class="bg-slate-50 text-slate-500 text-xs uppercase border-b border-slate-200">
                                <th class="py-3.5 px-6">SKU</th>
                                <th class="py-3.5 px-6">Product Name</th>
                                <th class="py-3.5 px-6">Category</th>
                                <th class="py-3.5 px-6 text-right">Unit Price</th>
                                <th class="py-3.5 px-6 text-center">In Stock</th>
                                <th class="py-3.5 px-6">Status</th>
                                <th class="py-3.5 px-6 text-right">Quick Adjust</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-200 text-sm">
                            ${products.map(p => {
                                const isLow = p.stock <= p.minStock;
                                return `
                                <tr class="hover:bg-slate-50">
                                    <td class="py-3.5 px-6 font-mono text-xs text-slate-500">${p.sku}</td>
                                    <td class="py-3.5 px-6 font-medium text-slate-800">${p.name}</td>
                                    <td class="py-3.5 px-6"><span class="px-2.5 py-0.5 bg-slate-100 text-slate-600 rounded text-xs">${p.category}</span></td>
                                    <td class="py-3.5 px-6 text-right font-medium">$${p.price.toFixed(2)}</td>
                                    <td class="py-3.5 px-6 text-center font-bold ${isLow ? 'text-amber-600' : 'text-slate-800'}">${p.stock}</td>
                                    <td class="py-3.5 px-6">
                                        ${p.stock === 0 
                                            ? '<span class="px-2.5 py-1 text-xs font-medium rounded-full bg-rose-100 text-rose-700">Out of Stock</span>'
                                            : isLow 
                                                ? '<span class="px-2.5 py-1 text-xs font-medium rounded-full bg-amber-100 text-amber-700">Low Stock</span>'
                                                : '<span class="px-2.5 py-1 text-xs font-medium rounded-full bg-emerald-100 text-emerald-700">Healthy</span>'
                                        }
                                    </td>
                                    <td class="py-3.5 px-6 text-right">
                                        <div class="inline-flex items-center gap-1">
                                            <button onclick="adjustStock('${p.id}', -1)" class="w-7 h-7 rounded bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold">-</button>
                                            <button onclick="adjustStock('${p.id}', 5)" class="px-2 h-7 rounded bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-xs font-semibold">+5</button>
                                            <button onclick="deleteProduct('${p.id}')" class="w-7 h-7 rounded hover:bg-rose-50 text-rose-500 flex items-center justify-center ml-1">
                                                <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
                                            </button>
                                        </div>
                                    </td>
                                </tr>
                            `}).join('')}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    `;
    lucide.createIcons();
}

function handleStockSearch(val) {
    stockSearchQuery = val;
    renderStock();
}

function handleStockFilter(val) {
    stockFilter = val;
    renderStock();
}

function adjustStock(id, delta) {
    const prod = store.state.products.find(p => p.id === id);
    if (prod) {
        prod.stock = Math.max(0, prod.stock + delta);
        store.save();
        renderStock();
        showToast(`Updated ${prod.name} stock to ${prod.stock}`, 'info');
    }
}

function deleteProduct(id) {
    store.state.products = store.state.products.filter(p => p.id !== id);
    store.save();
    renderStock();
    showToast('Product removed from catalog', 'info');
}

function openAddProductModal() {
    openModal(`
        <div class="p-6 space-y-4">
            <h3 class="text-lg font-bold text-slate-800">Add New Inventory Item</h3>
            <div class="grid grid-cols-2 gap-3">
                <div class="col-span-2">
                    <label class="block text-xs font-medium text-slate-600 mb-1">Product Name *</label>
                    <input type="text" id="new-prod-name" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                </div>
                <div>
                    <label class="block text-xs font-medium text-slate-600 mb-1">SKU Code *</label>
                    <input type="text" id="new-prod-sku" placeholder="ELC-099" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                </div>
                <div>
                    <label class="block text-xs font-medium text-slate-600 mb-1">Category</label>
                    <select id="new-prod-cat" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white">
                        <option>Electronics</option>
                        <option>Furniture</option>
                        <option>Accessories</option>
                        <option>Audio</option>
                    </select>
                </div>
                <div>
                    <label class="block text-xs font-medium text-slate-600 mb-1">Selling Price ($) *</label>
                    <input type="number" id="new-prod-price" step="0.01" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                </div>
                <div>
                    <label class="block text-xs font-medium text-slate-600 mb-1">Initial Stock Qty *</label>
                    <input type="number" id="new-prod-stock" value="10" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                </div>
            </div>
            <div class="flex justify-end gap-2 pt-3 border-t border-slate-100">
                <button onclick="closeModal()" class="px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-lg">Cancel</button>
                <button onclick="saveNewProduct()" class="px-4 py-2 text-xs font-medium bg-indigo-600 text-white hover:bg-indigo-700 rounded-lg">Save Product</button>
            </div>
        </div>
    `);
}

function saveNewProduct() {
    const name = document.getElementById('new-prod-name').value.trim();
    const sku = document.getElementById('new-prod-sku').value.trim();
    const category = document.getElementById('new-prod-cat').value;
    const price = parseFloat(document.getElementById('new-prod-price').value);
    const stock = parseInt(document.getElementById('new-prod-stock').value, 10);

    if (!name || !sku || isNaN(price) || isNaN(stock)) {
        return showToast('Please fill all required product fields', 'error');
    }

    store.state.products.push({
        id: 'PRD-' + Date.now().toString().slice(-4),
        name, sku, category, price, cost: price * 0.6, stock, minStock: 5
    });
    store.save();
    closeModal();
    renderStock();
    showToast(`${name} added to inventory!`, 'success');
}
