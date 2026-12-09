let activeChannel = '#general';

function renderMessaging() {
    const container = document.getElementById('app-content');
    const channels = ['#general', '#sales-alerts', '#warehouse'];
    const msgs = store.state.messages.filter(m => m.channel === activeChannel);

    const badge = document.getElementById('unread-msg-badge');
    if (badge) badge.classList.add('hidden');

    container.innerHTML = `
        <div class="bg-white rounded-xl border border-slate-200 shadow-xs h-[calc(100vh-8rem)] flex overflow-hidden animate-fade-in">
            <div class="w-56 bg-slate-50 border-r border-slate-200 p-4 flex flex-col">
                <h3 class="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">Team Channels</h3>
                <div class="space-y-1">
                    ${channels.map(ch => `
                        <button onclick="switchChannel('${ch}')" class="w-full text-left px-3 py-2 rounded-lg text-sm font-medium transition-colors ${activeChannel === ch ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-200/70'}">
                            ${ch}
                        </button>
                    `).join('')}
                </div>

                <h3 class="text-xs font-semibold text-slate-400 uppercase tracking-wider mt-6 mb-3">Online Team</h3>
                <div class="space-y-2.5 overflow-y-auto">
                    ${store.state.staff.map(s => `
                        <div class="flex items-center gap-2 text-xs">
                            <span class="w-2 h-2 rounded-full ${s.status === 'Absent' ? 'bg-slate-300' : 'bg-emerald-500'}"></span>
                            <span class="text-slate-700 font-medium truncate">${s.name}</span>
                        </div>
                    `).join('')}
                </div>
            </div>

            <div class="flex-1 flex flex-col">
                <div class="h-14 px-6 border-b border-slate-200 flex items-center justify-between">
                    <div>
                        <h3 class="font-bold text-slate-800">${activeChannel}</h3>
                        <p class="text-xs text-slate-500">Internal department broadcast & real-time updates</p>
                    </div>
                </div>

                <div id="chat-feed" class="flex-1 p-6 overflow-y-auto space-y-4 bg-slate-50/40">
                    ${msgs.map(m => {
                        const isMe = m.sender === 'Aarav Sharma';
                        return `
                        <div class="flex flex-col ${isMe ? 'items-end' : 'items-start'}">
                            <div class="flex items-center gap-2 mb-1">
                                <span class="text-xs font-semibold text-slate-700">${m.sender}</span>
                                <span class="text-[11px] text-slate-400">${m.role} • ${m.time}</span>
                            </div>
                            <div class="max-w-md px-4 py-2.5 rounded-2xl text-sm ${isMe ? 'bg-indigo-600 text-white rounded-br-none' : 'bg-white border border-slate-200 text-slate-800 rounded-bl-none shadow-2xs'}">
                                ${m.text}
                            </div>
                        </div>
                    `}).join('')}
                </div>

                <form onsubmit="sendChatMessage(event)" class="p-4 bg-white border-t border-slate-200 flex gap-3">
                    <input type="text" id="chat-input" placeholder="Message ${activeChannel}..." class="flex-1 px-4 py-2.5 text-sm border border-slate-300 rounded-xl focus:outline-none focus:border-indigo-500">
                    <button type="submit" class="bg-indigo-600 hover:bg-indigo-700 text-white px-5 py-2.5 rounded-xl text-sm font-medium flex items-center gap-2">
                        <span>Send</span> <i data-lucide="send" class="w-4 h-4"></i>
                    </button>
                </form>
            </div>
        </div>
    `;
    lucide.createIcons();
    const feed = document.getElementById('chat-feed');
    if (feed) feed.scrollTop = feed.scrollHeight;
}

function switchChannel(ch) {
    activeChannel = ch;
    renderMessaging();
}

function sendChatMessage(e) {
    e.preventDefault();
    const input = document.getElementById('chat-input');
    const text = input.value.trim();
    if (!text) return;

    store.state.messages.push({
        id: Date.now(),
        channel: activeChannel,
        sender: 'Aarav Sharma',
        role: 'Admin',
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        text
    });
    store.save();
    renderMessaging();
}
