(function () {
    if (document.getElementById('starmall-ai-fab')) return;

    const root = document.createElement('div');
    root.innerHTML = `
        <button id="starmall-ai-fab" title="联系在线客服">💬 在线客服</button>
        <div id="starmall-ai-drawer">
            <div class="ai-header">
                <div class="ai-header-left">
                    <div class="ai-avatar">星</div>
                    <div>
                        <div class="ai-title">星选在线客服 · 小星</div>
                        <div class="ai-subtitle"><span class="ai-online-dot"></span>7×24h 在线 · 专属购物顾问</div>
                    </div>
                </div>
                <div class="ai-header-actions">
                    <button class="ai-pill-btn" id="ai-close-btn" title="收起">✕</button>
                </div>
            </div>
            <div class="ai-messages" id="ai-messages"></div>
            <div class="ai-input-bar">
                <input type="file" id="ai-ocr-input" accept="image/*" style="display:none;">
                <button class="ai-icon-btn" id="ai-ocr-btn" title="发送图片">📷</button>
                <button class="ai-icon-btn" id="ai-asr-btn" title="语音输入">🎙️</button>
                <input type="text" id="ai-text-input" placeholder="请输入您想咨询的问题...">
                <button id="ai-send-btn">发送</button>
            </div>
        </div>
    `;
    document.body.appendChild(root);

    const fab = document.getElementById('starmall-ai-fab');
    const drawer = document.getElementById('starmall-ai-drawer');
    const closeBtn = document.getElementById('ai-close-btn');
    const messagesEl = document.getElementById('ai-messages');
    const textInput = document.getElementById('ai-text-input');
    const sendBtn = document.getElementById('ai-send-btn');
    const ocrBtn = document.getElementById('ai-ocr-btn');
    const ocrInput = document.getElementById('ai-ocr-input');
    const asrBtn = document.getElementById('ai-asr-btn');

    let isBusy = false;
    let initialized = false;
    let currentAudio = null;
    let currentAudioBtn = null;
    let currentAudioUrl = null;

    function escapeHtml(str) {
        return String(str || '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
    }

    function formatChatText(raw) {
        let s = escapeHtml(raw || '');
        s = s.replace(/^\|?[\s:-]+\|[\s|:-]*$/gm, '');
        s = s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
        s = s.replace(/^###\s+(.+)$/gm, '<strong>$1</strong>');
        s = s.replace(/^##\s+(.+)$/gm, '<strong>$1</strong>');
        s = s.replace(/\n{3,}/g, '\n\n');
        return s.trim();
    }

    function stopCurrentAudio() {
        if (currentAudio) {
            try { currentAudio.pause(); currentAudio.currentTime = 0; } catch (e) {}
            currentAudio = null;
        }
        if (currentAudioUrl) {
            try { URL.revokeObjectURL(currentAudioUrl); } catch (e) {}
            currentAudioUrl = null;
        }
        if (currentAudioBtn) {
            currentAudioBtn.textContent = '🔊 语音播报';
            currentAudioBtn.classList.remove('playing');
            currentAudioBtn = null;
        }
    }

    function renderWelcomeCard() {
        const card = document.createElement('div');
        card.className = 'ai-msg bot';
        card.innerHTML = `
            <div class="ai-welcome-card">
                <div class="ai-welcome-hi">您好，欢迎光临星选优品 😊</div>
                <div class="ai-welcome-desc">我是您的专属客服小星，选购推荐、查订单物流、问价格售后都可以随时找我。</div>
                <div class="ai-guess-title">猜你想问</div>
                <div class="ai-guess-list">
                    <button type="button" class="ai-guess-item" data-q="最近有什么热门好物推荐吗？">
                        <span>最近有什么热门好物推荐？</span><i>›</i>
                    </button>
                    <button type="button" class="ai-guess-item" data-q="想买一台新款旗舰手机，帮我推荐几款">
                        <span>想买一台新款旗舰手机，帮我推荐几款</span><i>›</i>
                    </button>
                    <button type="button" class="ai-guess-item" data-q="帮我查询一下我的订单状态和价格">
                        <span>帮我查询一下我的订单状态和价格</span><i>›</i>
                    </button>
                    <button type="button" class="ai-guess-item" data-q="请问下单后多久发货？支持7天无理由退换吗？">
                        <span>下单后多久发货？支持 7 天无理由退换吗？</span><i>›</i>
                    </button>
                </div>
            </div>
        `;
        card.querySelectorAll('.ai-guess-item').forEach(btn => {
            btn.addEventListener('click', () => sendMessage(btn.getAttribute('data-q')));
        });
        messagesEl.appendChild(card);
        messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    function renderGoodsAndActions(wrap, text, goods) {
        if (goods && goods.length > 0) {
            const listEl = document.createElement('div');
            listEl.className = 'ai-goods-list';
            listEl.innerHTML = goods.map(g => `
                <div class="ai-goods-card">
                    <img src="${escapeHtml(g.goodsCoverImg || '/mall/image/new-bee-logo-3.png')}" alt="">
                    <div class="ai-goods-info">
                        <div class="ai-goods-name" title="${escapeHtml(g.goodsName)}">${escapeHtml(g.goodsName)}</div>
                        <div class="ai-goods-price">¥${escapeHtml(g.sellingPrice)}</div>
                    </div>
                    <a class="ai-buy-btn" href="${escapeHtml(g.detailUrl || ('/goods/detail/' + g.goodsId))}">去购买</a>
                </div>
            `).join('');
            wrap.appendChild(listEl);
        }

        const actionsEl = document.createElement('div');
        actionsEl.className = 'ai-msg-actions';
        const ttsBtn = document.createElement('button');
        ttsBtn.type = 'button';
        ttsBtn.className = 'ai-tts-btn';
        ttsBtn.textContent = '🔊 语音播报';
        ttsBtn.addEventListener('click', () => toggleTTS(text, ttsBtn));
        actionsEl.appendChild(ttsBtn);
        wrap.appendChild(actionsEl);
        messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    function appendMessage(role, text, goods) {
        const wrap = document.createElement('div');
        wrap.className = 'ai-msg ' + role;
        const bubble = document.createElement('div');
        bubble.className = 'ai-bubble';
        bubble.innerHTML = role === 'bot' ? formatChatText(text) : escapeHtml(text);
        wrap.appendChild(bubble);
        if (role === 'bot' && goods !== undefined) {
            renderGoodsAndActions(wrap, text, goods);
        }
        messagesEl.appendChild(wrap);
        messagesEl.scrollTop = messagesEl.scrollHeight;
        return {wrap, bubble};
    }

    async function toggleTTS(text, btn) {
        if (currentAudioBtn === btn) {
            stopCurrentAudio();
            return;
        }
        stopCurrentAudio();
        currentAudioBtn = btn;
        btn.textContent = '⏳ 准备中...';
        btn.classList.add('playing');
        try {
            const resp = await fetch('/api/agent/tts', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({text: text, voice_id: 'stella'})
            });
            if (!resp.ok) throw new Error('TTS error');
            if (currentAudioBtn !== btn) return;
            const blob = await resp.blob();
            if (currentAudioBtn !== btn) return;
            const url = URL.createObjectURL(blob);
            const audio = new Audio(url);
            currentAudio = audio;
            currentAudioUrl = url;
            btn.textContent = '⏹ 停止播放';
            audio.onended = () => { if (currentAudioBtn === btn) stopCurrentAudio(); };
            audio.onerror = () => { if (currentAudioBtn === btn) stopCurrentAudio(); };
            await audio.play();
        } catch (e) {
            stopCurrentAudio();
            btn.textContent = '语音暂不可用';
            setTimeout(() => { btn.textContent = '🔊 语音播报'; }, 1800);
        }
    }

    async function sendMessage(msg) {
        const text = (msg !== undefined ? msg : textInput.value).trim();
        if (!text || isBusy) return;
        isBusy = true;
        sendBtn.disabled = true;
        textInput.value = '';
        appendMessage('user', text);

        // 创建流式输出气泡
        const wrap = document.createElement('div');
        wrap.className = 'ai-msg bot';
        const bubble = document.createElement('div');
        bubble.className = 'ai-bubble ai-streaming';
        bubble.innerHTML = '<span class="ai-typing-dots">正在思考</span>';
        wrap.appendChild(bubble);
        messagesEl.appendChild(wrap);
        messagesEl.scrollTop = messagesEl.scrollHeight;

        let fullText = '';
        let recommendedGoods = [];

        try {
            const resp = await fetch('/api/agent/chat/stream', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({message: text})
            });
            if (!resp.ok || !resp.body) throw new Error('stream failed');

            const reader = resp.body.getReader();
            const decoder = new TextDecoder('utf-8');
            let buffer = '';

            while (true) {
                const {value, done} = await reader.read();
                if (done) break;
                buffer += decoder.decode(value, {stream: true});
                const lines = buffer.split('\n');
                buffer = lines.pop() || '';
                for (const rawLine of lines) {
                    const line = rawLine.trim();
                    if (!line.startsWith('data:')) continue;
                    const jsonStr = line.slice(5).trim();
                    if (!jsonStr) continue;
                    try {
                        const evt = JSON.parse(jsonStr);
                        if (evt.type === 'delta' && evt.content) {
                            fullText += evt.content;
                            bubble.innerHTML = formatChatText(fullText) + '<span class="ai-cursor"></span>';
                            messagesEl.scrollTop = messagesEl.scrollHeight;
                        } else if (evt.type === 'done') {
                            recommendedGoods = evt.recommended_goods || [];
                        }
                    } catch (e) {}
                }
            }
            bubble.classList.remove('ai-streaming');
            if (!fullText.trim()) fullText = '您好，请问还有什么可以帮到您？';
            bubble.innerHTML = formatChatText(fullText);
            renderGoodsAndActions(wrap, fullText, recommendedGoods);
        } catch (e) {
            bubble.classList.remove('ai-streaming');
            bubble.textContent = '当前咨询人数较多，请稍后再试。';
        } finally {
            isBusy = false;
            sendBtn.disabled = false;
            textInput.focus();
        }
    }

    async function loadHistoryOrWelcome() {
        if (initialized) return;
        initialized = true;
        try {
            const resp = await fetch('/api/agent/history');
            const data = await resp.json();
            const list = data.history || [];
            if (list.length > 0) {
                for (const item of list) {
                    appendMessage('user', item.user_msg);
                    appendMessage('bot', item.assistant_msg, item.recommended_goods || []);
                }
                return;
            }
        } catch (e) {}
        renderWelcomeCard();
    }

    // 图片上传识别
    ocrBtn.addEventListener('click', () => ocrInput.click());
    ocrInput.addEventListener('change', async () => {
        const file = ocrInput.files && ocrInput.files[0];
        if (!file) return;
        ocrInput.value = '';
        const {wrap} = appendMessage('bot', '正在查看您发送的图片...');
        try {
            const fd = new FormData();
            fd.append('file', file);
            const resp = await fetch('/api/agent/ocr', {method: 'POST', body: fd});
            const data = await resp.json();
            wrap.remove();
            if (data.text) {
                sendMessage(`我发送了一张图片，内容如下，请帮我看看：\n${data.text}`);
            } else {
                appendMessage('bot', '图片内容不太清晰，方便直接打字告诉我吗？');
            }
        } catch (e) {
            wrap.remove();
            appendMessage('bot', '图片上传失败，请稍后重试。');
        }
    });

    // 语音输入（浏览器录音 -> WAV）
    let audioCtx = null, mediaStream = null, processor = null, pcmChunks = [], recording = false;

    function encodeWAV(chunks, sampleRate) {
        const length = chunks.reduce((acc, c) => acc + c.length, 0);
        const buffer = new ArrayBuffer(44 + length * 2);
        const view = new DataView(buffer);
        const writeStr = (o, s) => { for (let i = 0; i < s.length; i++) view.setUint8(o + i, s.charCodeAt(i)); };
        writeStr(0, 'RIFF');
        view.setUint32(4, 36 + length * 2, true);
        writeStr(8, 'WAVE');
        writeStr(12, 'fmt ');
        view.setUint32(16, 16, true);
        view.setUint16(20, 1, true);
        view.setUint16(22, 1, true);
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, sampleRate * 2, true);
        view.setUint16(32, 2, true);
        view.setUint16(34, 16, true);
        writeStr(36, 'data');
        view.setUint32(40, length * 2, true);
        let offset = 44;
        for (const chunk of chunks) {
            for (let i = 0; i < chunk.length; i++) {
                const s = Math.max(-1, Math.min(1, chunk[i]));
                view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
                offset += 2;
            }
        }
        return new Blob([view], {type: 'audio/wav'});
    }

    asrBtn.addEventListener('click', async () => {
        if (!recording) {
            try {
                mediaStream = await navigator.mediaDevices.getUserMedia({audio: true});
                audioCtx = new (window.AudioContext || window.webkitAudioContext)({sampleRate: 16000});
                const source = audioCtx.createMediaStreamSource(mediaStream);
                processor = audioCtx.createScriptProcessor(4096, 1, 1);
                pcmChunks = [];
                processor.onaudioprocess = e => {
                    pcmChunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
                };
                source.connect(processor);
                processor.connect(audioCtx.destination);
                recording = true;
                asrBtn.classList.add('recording');
                asrBtn.title = '正在录音，点击结束并发送';
            } catch (e) {
                appendMessage('bot', '未获取到麦克风权限，请在浏览器地址栏允许麦克风后重试。');
            }
        } else {
            recording = false;
            asrBtn.classList.remove('recording');
            asrBtn.title = '语音输入';
            const sr = audioCtx ? audioCtx.sampleRate : 16000;
            if (processor) processor.disconnect();
            if (mediaStream) mediaStream.getTracks().forEach(t => t.stop());
            if (audioCtx) audioCtx.close();
            const wavBlob = encodeWAV(pcmChunks, sr);
            const {wrap} = appendMessage('bot', '正在识别语音...');
            try {
                const fd = new FormData();
                fd.append('file', wavBlob, 'voice.wav');
                const resp = await fetch('/api/agent/asr', {method: 'POST', body: fd});
                const data = await resp.json();
                wrap.remove();
                if (data.text) {
                    sendMessage(data.text);
                } else {
                    appendMessage('bot', '没有听清您说的内容，请再试一次。');
                }
            } catch (e) {
                wrap.remove();
                appendMessage('bot', '语音识别失败，请直接打字提问。');
            }
        }
    });

    fab.addEventListener('click', () => {
        drawer.classList.toggle('open');
        if (!drawer.classList.contains('open')) {
            stopCurrentAudio();
        } else {
            loadHistoryOrWelcome();
        }
    });

    closeBtn.addEventListener('click', () => {
        stopCurrentAudio();
        drawer.classList.remove('open');
    });

    sendBtn.addEventListener('click', () => sendMessage());
    textInput.addEventListener('keydown', e => { if (e.key === 'Enter') sendMessage(); });
})();
