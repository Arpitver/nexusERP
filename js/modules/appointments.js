function renderAppointments() {
    const container = document.getElementById('app-content');
    const appts = [...store.state.appointments].sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time));

    container.innerHTML = `
        <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 animate-fade-in">
            <div class="lg:col-span-4 bg-white p-6 rounded-xl border border-slate-200 shadow-xs h-fit space-y-4">
                <div>
                    <h3 class="text-base font-semibold text-slate-800">Book Appointment</h3>
                    <p class="text-xs text-slate-500">Schedule client demos, consultations, or reviews</p>
                </div>

                <div class="space-y-3">
                    <div>
                        <label class="block text-xs font-medium text-slate-600 mb-1">Client Name & Company *</label>
                        <input type="text" id="apt-client" placeholder="e.g. Sarah Jenkins (Nova)" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                    </div>
                    <div>
                        <label class="block text-xs font-medium text-slate-600 mb-1">Meeting Purpose / Service *</label>
                        <input type="text" id="apt-service" placeholder="e.g. Product Consultation" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                    </div>
                    <div class="grid grid-cols-2 gap-3">
                        <div>
                            <label class="block text-xs font-medium text-slate-600 mb-1">Date *</label>
                            <input type="date" id="apt-date" value="${new Date().toISOString().split('T')[0]}" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                        </div>
                        <div>
                            <label class="block text-xs font-medium text-slate-600 mb-1">Time *</label>
                            <input type="time" id="apt-time" value="15:00" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                        </div>
                    </div>
                    <div>
                        <label class="block text-xs font-medium text-slate-600 mb-1">Assigned Staff</label>
                        <select id="apt-staff" class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white">
                            ${store.state.staff.map(s => `<option value="${s.name}">${s.name} (${s.role})</option>`).join('')}
                        </select>
                    </div>
                    <div>
                        <label class="block text-xs font-medium text-slate-600 mb-1">Notes</label>
                        <textarea id="apt-notes" rows="2" placeholder="Agenda or special requests..." class="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"></textarea>
                    </div>
                    <button onclick="addAppointment()" class="w-full bg-indigo-600 hover:bg-indigo-700 text-white py-2.5 rounded-lg text-sm font-medium transition-colors flex items-center justify-center gap-2">
                        <i data-lucide="calendar-plus" class="w-4 h-4"></i> Schedule Appointment
                    </button>
                </div>
            </div>

            <div class="lg:col-span-8 space-y-4">
                <div class="bg-white p-5 rounded-xl border border-slate-200 shadow-xs flex items-center justify-between">
                    <div>
                        <h3 class="text-base font-semibold text-slate-800">Scheduled Appointments (${appts.length})</h3>
                        <p class="text-xs text-slate-500">Manage upcoming meetings and status updates</p>
                    </div>
                </div>

                <div class="space-y-3">
                    ${appts.map(a => `
                        <div class="bg-white p-5 rounded-xl border border-slate-200 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                            <div class="flex items-start gap-4">
                                <div class="bg-indigo-50 text-indigo-700 px-3 py-2 rounded-lg text-center min-w-[80px]">
                                    <p class="text-xs font-bold">${a.time}</p>
                                    <p class="text-[11px] text-indigo-500">${a.date}</p>
                                </div>
                                <div>
                                    <div class="flex items-center gap-2">
                                        <h4 class="font-bold text-slate-800 text-sm">${a.client}</h4>
                                        <span class="px-2 py-0.5 text-[11px] font-medium rounded-full ${
                                            a.status === 'Confirmed' ? 'bg-emerald-100 text-emerald-700' :
                                            a.status === 'Completed' ? 'bg-slate-100 text-slate-600' : 'bg-amber-100 text-amber-700'
                                        }">${a.status}</span>
                                    </div>
                                    <p class="text-xs font-medium text-indigo-600 mt-0.5">${a.service} • Host: ${a.staff}</p>
                                    ${a.notes ? `<p class="text-xs text-slate-500 mt-1">${a.notes}</p>` : ''}
                                </div>
                            </div>

                            <div class="flex items-center gap-2 self-end sm:self-center">
                                ${a.status !== 'Completed' ? `
                                    <button onclick="updateApptStatus('${a.id}', 'Completed')" class="px-3 py-1.5 text-xs bg-emerald-50 text-emerald-700 hover:bg-emerald-100 rounded-lg font-medium">
                                        Complete
                                    </button>
                                ` : ''}
                                <button onclick="deleteAppt('${a.id}')" class="p-1.5 text-rose-500 hover:bg-rose-50 rounded-lg">
                                    <i data-lucide="trash-2" class="w-4 h-4"></i>
                                </button>
                            </div>
                        </div>
                    `).join('')}
                </div>
            </div>
        </div>
    `;
    lucide.createIcons();
}

function addAppointment() {
    const client = document.getElementById('apt-client').value.trim();
    const service = document.getElementById('apt-service').value.trim();
    const date = document.getElementById('apt-date').value;
    const time = document.getElementById('apt-time').value;
    const staff = document.getElementById('apt-staff').value;
    const notes = document.getElementById('apt-notes').value.trim();

    if (!client || !service || !date || !time) {
        return showToast('Please fill client, service, date, and time', 'error');
    }

    store.state.appointments.push({
        id: 'APT-' + Date.now().toString().slice(-4),
        client, service, date, time, staff, status: 'Confirmed', notes
    });
    store.save();
    renderAppointments();
    showToast('Appointment scheduled!', 'success');
}

function updateApptStatus(id, status) {
    const appt = store.state.appointments.find(a => a.id === id);
    if (appt) {
        appt.status = status;
        store.save();
        renderAppointments();
        showToast(`Appointment marked ${status}`, 'info');
    }
}

function deleteAppt(id) {
    store.state.appointments = store.state.appointments.filter(a => a.id !== id);
    store.save();
    renderAppointments();
    showToast('Appointment cancelled', 'info');
}
