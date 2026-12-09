function renderAttendance() {
    const container = document.getElementById('app-content');
    const staff = store.state.staff;

    const presentCount = staff.filter(s => s.status === 'Present').length;
    const lateCount = staff.filter(s => s.status === 'Late').length;
    const absentCount = staff.filter(s => s.status === 'Absent').length;

    container.innerHTML = `
        <div class="space-y-6 animate-fade-in">
            <div class="grid grid-cols-1 sm:grid-cols-4 gap-4">
                <div class="bg-white p-4 rounded-xl border border-slate-200 flex items-center justify-between">
                    <div><p class="text-xs text-slate-500">Total Staff</p><p class="text-xl font-bold text-slate-800">${staff.length}</p></div>
                    <span class="p-2.5 bg-slate-100 rounded-lg text-slate-600"><i data-lucide="users" class="w-5 h-5"></i></span>
                </div>
                <div class="bg-white p-4 rounded-xl border border-slate-200 flex items-center justify-between">
                    <div><p class="text-xs text-slate-500">On Time / Present</p><p class="text-xl font-bold text-emerald-600">${presentCount}</p></div>
                    <span class="p-2.5 bg-emerald-50 rounded-lg text-emerald-600"><i data-lucide="user-check" class="w-5 h-5"></i></span>
                </div>
                <div class="bg-white p-4 rounded-xl border border-slate-200 flex items-center justify-between">
                    <div><p class="text-xs text-slate-500">Late Arrivals</p><p class="text-xl font-bold text-amber-600">${lateCount}</p></div>
                    <span class="p-2.5 bg-amber-50 rounded-lg text-amber-600"><i data-lucide="clock" class="w-5 h-5"></i></span>
                </div>
                <div class="bg-white p-4 rounded-xl border border-slate-200 flex items-center justify-between">
                    <div><p class="text-xs text-slate-500">Absent / Leave</p><p class="text-xl font-bold text-rose-600">${absentCount}</p></div>
                    <span class="p-2.5 bg-rose-50 rounded-lg text-rose-600"><i data-lucide="user-x" class="w-5 h-5"></i></span>
                </div>
            </div>

            <div class="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
                <div class="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
                    <div>
                        <h3 class="text-base font-semibold text-slate-800">Daily Staff Attendance Log</h3>
                        <p class="text-xs text-slate-500">Date: ${new Date().toDateString()}</p>
                    </div>
                    <button onclick="openAddStaffModal()" class="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-xs font-medium flex items-center gap-1.5">
                        <i data-lucide="user-plus" class="w-4 h-4"></i> Add Employee
                    </button>
                </div>

                <div class="overflow-x-auto">
                    <table class="w-full text-left border-collapse">
                        <thead>
                            <tr class="bg-slate-50 text-slate-500 text-xs uppercase border-b border-slate-200">
                                <th class="py-3.5 px-6">Employee</th>
                                <th class="py-3.5 px-6">Department</th>
                                <th class="py-3.5 px-6">Check-In</th>
                                <th class="py-3.5 px-6">Check-Out</th>
                                <th class="py-3.5 px-6">Status</th>
                                <th class="py-3.5 px-6 text-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-200 text-sm">
                            ${staff.map(emp => `
                                <tr class="hover:bg-slate-50">
                                    <td class="py-3.5 px-6">
                                        <div class="flex items-center gap-3">
                                            <div class="w-8 h-8 rounded-full bg-indigo-100 text-indigo-700 font-semibold text-xs flex items-center justify-center">${emp.avatar}</div>
                                            <div>
                                                <p class="font-medium text-slate-800">${emp.name}</p>
                                                <p class="text-xs text-slate-500">${emp.role}</p>
                                            </div>
                                        </div>
                                    </td>
                                    <td class="py-3.5 px-6 text-slate-600">${emp.department}</td>
                                    <td class="py-3.5 px-6 font-mono text-xs">${emp.checkIn}</td>
                                    <td class="py-3.5 px-6 font-mono text-xs">${emp.checkOut}</td>
                                    <td class="py-3.5 px-6">
                                        <span class="px-2.5 py-1 text-xs font-medium rounded-full ${
                                            emp.status === 'Present' ? 'bg-emerald-100 text-emerald-700' :
                                            emp.status === 'Late' ? 'bg-amber-100 text-amber-700' : 'bg-rose-100 text-rose-700'
                                        }">${emp.status}</span>
                                    </td>
                                    <td class="py-3.5 px-6 text-right space-x-1">
                                        <button onclick="punchStaff('${emp.id}', 'in')" class="px-2.5 py-1 text-xs bg-emerald-50 text-emerald-700 hover:bg-emerald-100 rounded font-medium">Clock In</button>
                                        <button onclick="punchStaff('${emp.id}', 'out')" class="px-2.5 py-1 text-xs bg-slate-100 text-slate-700 hover:bg-slate-200 rounded font-medium">Clock Out</button>
                                        <button onclick="punchStaff('${emp.id}', 'absent')" class="px-2.5 py-1 text-xs bg-rose-50 text-rose-700 hover:bg-rose-100 rounded font-medium">Absent</button>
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
}

function punchStaff(id, action) {
    const emp = store.state.staff.find(s => s.id === id);
    if (!emp) return;
    const nowTime = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

    if (action === 'in') {
        emp.status = 'Present';
        emp.checkIn = nowTime;
        emp.checkOut = '-';
        showToast(`${emp.name} clocked in at ${nowTime}`, 'success');
    } else if (action === 'out') {
        emp.checkOut = nowTime;
        showToast(`${emp.name} clocked out at ${nowTime}`, 'info');
    } else if (action === 'absent') {
        emp.status = 'Absent';
        emp.checkIn = '-';
        emp.checkOut = '-';
        showToast(`${emp.name} marked Absent`, 'info');
    }
    store.save();
    renderAttendance();
}

function openAddStaffModal() {
    openModal(`
        <div class="p-6 space-y-4">
            <h3 class="text-lg font-bold text-slate-800">Register New Staff Member</h3>
            <div class="space-y-3">
                <div>
                    <label class="block text-xs font-medium text-slate-600 mb-1">Full Name *</label>
                    <input type="text" id="emp-name" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                </div>
                <div>
                    <label class="block text-xs font-medium text-slate-600 mb-1">Job Role *</label>
                    <input type="text" id="emp-role" placeholder="e.g. Sales Associate" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                </div>
                <div>
                    <label class="block text-xs font-medium text-slate-600 mb-1">Department</label>
                    <select id="emp-dept" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white">
                        <option>Sales</option>
                        <option>Operations</option>
                        <option>Warehouse</option>
                        <option>Finance</option>
                        <option>Support</option>
                    </select>
                </div>
            </div>
            <div class="flex justify-end gap-2 pt-3 border-t border-slate-100">
                <button onclick="closeModal()" class="px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-lg">Cancel</button>
                <button onclick="saveNewStaff()" class="px-4 py-2 text-xs font-medium bg-indigo-600 text-white hover:bg-indigo-700 rounded-lg">Add Staff</button>
            </div>
        </div>
    `);
}

function saveNewStaff() {
    const name = document.getElementById('emp-name').value.trim();
    const role = document.getElementById('emp-role').value.trim();
    const department = document.getElementById('emp-dept').value;
    if (!name || !role) return showToast('Name and Role are required', 'error');

    const initials = name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2);
    store.state.staff.push({
        id: 'EMP-' + Date.now().toString().slice(-3),
        name, role, department, status: 'Present',
        checkIn: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        checkOut: '-', avatar: initials
    });
    store.save();
    closeModal();
    renderAttendance();
    showToast(`${name} added to roster`, 'success');
}
