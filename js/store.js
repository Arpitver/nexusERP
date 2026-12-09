const STORAGE_KEY = 'nexus_erp_state_v1';

const defaultState = {
    products: [
        { id: 'PRD-101', name: 'Ergonomic Office Chair', category: 'Furniture', price: 249.00, cost: 140.00, stock: 18, minStock: 5, sku: 'FUR-001' },
        { id: 'PRD-102', name: 'Mechanical Wireless Keyboard', category: 'Electronics', price: 119.50, cost: 65.00, stock: 4, minStock: 10, sku: 'ELC-014' },
        { id: 'PRD-103', name: '27" 4K IPS Monitor', category: 'Electronics', price: 389.00, cost: 250.00, stock: 12, minStock: 4, sku: 'ELC-022' },
        { id: 'PRD-104', name: 'USB-C Docking Station', category: 'Accessories', price: 89.00, cost: 42.00, stock: 3, minStock: 8, sku: 'ACC-009' },
        { id: 'PRD-105', name: 'Standing Desk Frame (Dual Motor)', category: 'Furniture', price: 420.00, cost: 260.00, stock: 9, minStock: 3, sku: 'FUR-008' },
        { id: 'PRD-106', name: 'Noise-Cancelling Headset', category: 'Audio', price: 175.00, cost: 95.00, stock: 22, minStock: 6, sku: 'AUD-003' }
    ],
    invoices: [
        { id: 'INV-2026-001', customer: 'Apex Solutions Ltd', email: 'accounts@apex.io', date: new Date().toISOString().split('T')[0], items: [{ name: '27" 4K IPS Monitor', qty: 2, price: 389.00 }], subtotal: 778.00, tax: 77.80, total: 855.80, status: 'Paid' },
        { id: 'INV-2026-002', customer: 'BlueWave Media', email: 'billing@bluewave.com', date: new Date(Date.now() - 86400000).toISOString().split('T')[0], items: [{ name: 'Ergonomic Office Chair', qty: 3, price: 249.00 }], subtotal: 747.00, tax: 74.70, total: 821.70, status: 'Paid' },
        { id: 'INV-2026-003', customer: 'Vertex Labs', email: 'finance@vertexlabs.org', date: new Date(Date.now() - 2 * 86400000).toISOString().split('T')[0], items: [{ name: 'Standing Desk Frame (Dual Motor)', qty: 2, price: 420.00 }], subtotal: 840.00, tax: 84.00, total: 924.00, status: 'Pending' },
        { id: 'INV-2026-004', customer: 'Horizon Retail', email: 'ops@horizon.co', date: new Date(Date.now() - 5 * 86400000).toISOString().split('T')[0], items: [{ name: 'Noise-Cancelling Headset', qty: 5, price: 175.00 }], subtotal: 875.00, tax: 87.50, total: 962.50, status: 'Paid' }
    ],
    staff: [
        { id: 'EMP-01', name: 'Aarav Sharma', role: 'Operations Manager', department: 'Operations', status: 'Present', checkIn: '08:55 AM', checkOut: '-', avatar: 'AS' },
        { id: 'EMP-02', name: 'Priya Nair', role: 'Senior Sales Lead', department: 'Sales', status: 'Present', checkIn: '09:02 AM', checkOut: '-', avatar: 'PN' },
        { id: 'EMP-03', name: 'Rohan Verma', role: 'Inventory Specialist', department: 'Warehouse', status: 'Late', checkIn: '09:42 AM', checkOut: '-', avatar: 'RV' },
        { id: 'EMP-04', name: 'Ananya Gupta', role: 'Client Coordinator', department: 'Support', status: 'Absent', checkIn: '-', checkOut: '-', avatar: 'AG' },
        { id: 'EMP-05', name: 'Vikram Singh', role: 'Billing Accountant', department: 'Finance', status: 'Present', checkIn: '08:50 AM', checkOut: '-', avatar: 'VS' }
    ],
    messages: [
        { id: 1, channel: '#general', sender: 'Priya Nair', role: 'Sales Lead', time: '09:15 AM', text: 'Good morning team! Just closed the Apex Solutions monitor order.' },
        { id: 2, channel: '#general', sender: 'Rohan Verma', role: 'Inventory', time: '09:45 AM', text: 'Heads up: Mechanical Keyboards and USB-C Docks are running low on stock.' },
        { id: 3, channel: '#sales-alerts', sender: 'System Bot', role: 'Automation', time: '10:05 AM', text: 'Invoice INV-2026-001 ($855.80) marked as PAID.' },
        { id: 4, channel: '#warehouse', sender: 'Vikram Singh', role: 'Finance', time: '11:20 AM', text: 'Purchase order for restocking accessories has been approved.' }
    ],
    appointments: [
        { id: 'APT-101', client: 'Karan Malhotra (TechCorp)', service: 'Enterprise Bulk Quote', date: new Date().toISOString().split('T')[0], time: '11:30', staff: 'Priya Nair', status: 'Confirmed', notes: 'Needs 25 workstations quote' },
        { id: 'APT-102', client: 'Meera Joshi (DesignStudio)', service: 'Showroom Product Demo', date: new Date().toISOString().split('T')[0], time: '14:00', staff: 'Aarav Sharma', status: 'Confirmed', notes: 'Testing ergonomic chairs & standing desks' },
        { id: 'APT-103', client: 'Siddharth Rao (CloudNine)', service: 'Account Reconciliation', date: new Date(Date.now() + 86400000).toISOString().split('T')[0], time: '10:30', staff: 'Vikram Singh', status: 'Pending', notes: 'Q4 billing review' }
    ]
};

class ERPStore {
    constructor() {
        this.state = this.load();
    }

    load() {
        const saved = localStorage.getItem(STORAGE_KEY);
        if (saved) {
            try {
                return JSON.parse(saved);
            } catch (e) {
                console.error('Corrupt state, resetting:', e);
            }
        }
        this.save(defaultState);
        return JSON.parse(JSON.stringify(defaultState));
    }

    save(newState = this.state) {
        this.state = newState;
        localStorage.setItem(STORAGE_KEY, JSON.stringify(this.state));
        if (typeof updateBadges === 'function') updateBadges();
    }

    reset() {
        localStorage.removeItem(STORAGE_KEY);
        this.state = JSON.parse(JSON.stringify(defaultState));
        this.save();
    }
}

const store = new ERPStore();
