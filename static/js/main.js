document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    initBrewBuddy();
    initOrderTracking();
    initCustomerSupport();
});

function initNavigation() {
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    const toggleBtn = document.getElementById('sidebar-toggle');
    const closeBtn = document.getElementById('sidebar-close');

    function closeSidebar() {
        if (sidebar) sidebar.classList.remove('open');
        if (backdrop) backdrop.classList.remove('open');
    }

    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener('click', () => {
            sidebar.classList.add('open');
            if (backdrop) backdrop.classList.add('open');
        });
    }
    if (closeBtn) closeBtn.addEventListener('click', closeSidebar);
    if (backdrop) backdrop.addEventListener('click', closeSidebar);

    document.querySelectorAll('.sidebar-nav .nav-link').forEach((link) => {
        link.addEventListener('click', () => {
            if (window.innerWidth <= 768) {
                closeSidebar();
            }
        });
    });

    const notifBtn = document.getElementById('nav-notif-btn');
    const notifMenu = document.getElementById('nav-notif-menu');
    if (notifBtn && notifMenu) {
        notifBtn.addEventListener('click', (event) => {
            event.stopPropagation();
            const isOpen = !notifMenu.classList.contains('hidden');
            notifMenu.classList.toggle('hidden', isOpen);
            notifBtn.setAttribute('aria-expanded', String(!isOpen));
        });
        document.addEventListener('click', (event) => {
            if (!notifMenu.contains(event.target) && !notifBtn.contains(event.target)) {
                notifMenu.classList.add('hidden');
                notifBtn.setAttribute('aria-expanded', 'false');
            }
        });
    }
}

function initBrewBuddy() {
    const form = document.getElementById('brew-buddy-form');
    if (!form) {
        return;
    }

    const questionInput = document.getElementById('question-input');
    const approachSelect = document.getElementById('approach-select');
    const submitBtn = document.getElementById('ask-submit-btn');
    const submitLabel = document.getElementById('ask-submit-label');
    const chatMessages = document.getElementById('chat-messages');
    const chatWelcome = document.getElementById('chat-welcome');
    const chatResetBtn = document.getElementById('chat-reset-btn');
    const chatLoading = document.getElementById('chat-loading');
    const chatError = document.getElementById('chat-error');
    let previousQuestion = '';

    function scrollChatToBottom() {
        if (chatMessages) {
            chatMessages.scrollTop = chatMessages.scrollHeight;
        }
    }

    function appendUserBubble(text) {
        if (chatWelcome) chatWelcome.classList.add('hidden');
        if (chatResetBtn) chatResetBtn.classList.remove('hidden');
        const row = document.createElement('div');
        row.className = 'chat-row chat-row-user chat-turn';
        const bubble = document.createElement('div');
        bubble.className = 'chat-bubble chat-bubble-user';
        bubble.textContent = text;
        row.appendChild(bubble);
        chatMessages.insertBefore(row, chatLoading);
        scrollChatToBottom();
    }

    function modeBadgeClass(mode) {
        const normalized = String(mode || '').toLowerCase();
        if (normalized === 'api') return 'badge badge-api';
        if (normalized === 'guardrail') return 'badge badge-guardrail';
        if (normalized === 'api_error' || normalized === 'error') return 'badge badge-danger';
        return 'badge badge-mock';
    }

    function appendAiBubble(data) {
        const row = document.createElement('div');
        row.className = 'chat-row chat-row-ai chat-turn';

        const bubble = document.createElement('div');
        bubble.className = 'chat-bubble chat-bubble-ai';

        const head = document.createElement('div');
        head.className = 'chat-bubble-head';
        const nameEl = document.createElement('strong');
        nameEl.textContent = 'Brew Buddy';
        const badge = document.createElement('span');
        badge.className = modeBadgeClass(data.mode);
        badge.textContent = data.mode || 'UNKNOWN';
        head.append(nameEl, badge);

        const body = document.createElement('div');
        const detailText = data.mode === 'API_ERROR' && data.error ? `\n\nDetails: ${data.error}` : '';
        body.textContent = (data.answer || data.error || 'No response received.') + detailText;

        const meta = document.createElement('div');
        meta.className = 'chat-meta';
        const inTok = data.input_tokens !== null && data.input_tokens !== undefined ? data.input_tokens : 'N/A';
        const outTok = data.output_tokens !== null && data.output_tokens !== undefined ? data.output_tokens : 'N/A';
        const lat = data.latency_ms !== undefined ? `${data.latency_ms} ms` : 'N/A';
        [
            ['Input tokens: ', String(inTok)],
            ['Output tokens: ', String(outTok)],
            ['Latency: ', String(lat)],
        ].forEach(([label, val]) => {
            const span = document.createElement('span');
            span.appendChild(document.createTextNode(label));
            const strong = document.createElement('strong');
            strong.textContent = val;
            span.appendChild(strong);
            meta.appendChild(span);
        });

        const kbTags = document.createElement('div');
        kbTags.className = 'kb-tags';
        const entries = Array.isArray(data.retrieved_entries) ? data.retrieved_entries : [];
        if (entries.length === 0) {
            const tag = document.createElement('span');
            tag.className = 'kb-tag';
            tag.textContent = 'KB: None';
            kbTags.appendChild(tag);
        } else {
            entries.forEach((entry) => {
                const tag = document.createElement('span');
                tag.className = 'kb-tag';
                tag.textContent = `${entry.id} — ${entry.title}`;
                kbTags.appendChild(tag);
            });
        }

        bubble.append(head, body, meta, kbTags);
        row.appendChild(bubble);
        chatMessages.insertBefore(row, chatLoading);
        scrollChatToBottom();
    }

    document.querySelectorAll('.chip[data-sample], .welcome-card-btn[data-sample]').forEach((btn) => {
        btn.addEventListener('click', () => {
            questionInput.value = btn.getAttribute('data-sample') || '';
            questionInput.focus();
            if (btn.classList.contains('welcome-card-btn')) {
                form.requestSubmit();
            }
        });
    });

    if (chatResetBtn) {
        chatResetBtn.addEventListener('click', () => {
            chatMessages.querySelectorAll('.chat-turn').forEach((el) => el.remove());
            chatError.classList.add('hidden');
            if (chatWelcome) chatWelcome.classList.remove('hidden');
            chatResetBtn.classList.add('hidden');
            previousQuestion = '';
            questionInput.value = '';
            questionInput.focus();
        });
    }

    questionInput.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            form.requestSubmit();
        }
    });

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const question = questionInput.value.trim();
        if (!question) {
            chatError.textContent = 'Please enter a question for Brew Buddy.';
            chatError.classList.remove('hidden');
            return;
        }

        chatError.classList.add('hidden');
        appendUserBubble(question);
        questionInput.value = '';

        const askUrl = form.getAttribute('data-ask-url');
        const csrfInput = form.querySelector('input[name="csrfmiddlewaretoken"]');
        const csrfToken = csrfInput ? csrfInput.value : '';

        submitBtn.disabled = true;
        if (submitLabel) submitLabel.textContent = 'Sending...';
        chatLoading.classList.remove('hidden');
        scrollChatToBottom();

        try {
            const response = await fetch(askUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken,
                },
                body: JSON.stringify({
                    question,
                    approach: approachSelect ? approachSelect.value : 'improved',
                    previous_question: previousQuestion,
                }),
            });

            const data = await response.json();
            if (!response.ok) {
                chatError.textContent = data.error || 'Unable to process your question.';
                chatError.classList.remove('hidden');
                return;
            }
            previousQuestion = question;
            appendAiBubble(data);
        } catch (err) {
            chatError.textContent = 'Network error while contacting Brew Buddy. Please try again.';
            chatError.classList.remove('hidden');
        } finally {
            chatLoading.classList.add('hidden');
            submitBtn.disabled = false;
            if (submitLabel) submitLabel.textContent = 'Send';
            questionInput.focus();
        }
    });
}

function initOrderTracking() {
    const form = document.getElementById('order-search-form');
    if (!form) {
        return;
    }

    const searchInput = document.getElementById('order-search-input');
    const searchType = document.getElementById('order-search-type');
    const searchBtn = document.getElementById('order-search-btn');
    const loadingEl = document.getElementById('order-loading');
    const errorEl = document.getElementById('order-error');
    const emptyEl = document.getElementById('order-empty');
    const emptyLabel = document.getElementById('empty-query-label');
    const resultsEl = document.getElementById('order-results');

    const customerHeading = document.getElementById('customer-heading');
    const customerAvatar = document.getElementById('customer-avatar-initials');
    const customerMeta = document.getElementById('customer-match-meta');
    const profileBadges = document.getElementById('customer-profile-badges');
    const warningsEl = document.getElementById('customer-warnings');
    const tableBody = document.getElementById('orders-table-body');

    const searchApiUrl = form.getAttribute('data-search-api');
    const supportBaseUrl = form.getAttribute('data-support-url') || '/customer-support/';

    function renderSearchResults(data) {
        errorEl.classList.add('hidden');
        if (!data.found) {
            resultsEl.classList.add('hidden');
            emptyLabel.textContent = data.query || '';
            emptyEl.classList.remove('hidden');
            return;
        }

        emptyEl.classList.add('hidden');
        resultsEl.classList.remove('hidden');

        if (customerAvatar) {
            const cname = data.customer_name || 'C';
            customerAvatar.textContent = cname.slice(0, 1).toUpperCase();
        }
        customerHeading.textContent = `${data.customer_name || 'Customer'} (${data.customer_phone})`;
        const matchedSuffix = data.matched_order_id ? ` · Order ${data.matched_order_id}` : '';
        const firstEmail = data.orders[0] && data.orders[0].customer_email ? ` · ${data.orders[0].customer_email}` : '';
        customerMeta.textContent = `Matched via ${data.resolved_by}${matchedSuffix}${firstEmail}`;

        if (profileBadges) {
            profileBadges.innerHTML = '';
            const ordBadge = document.createElement('span');
            ordBadge.className = 'badge';
            ordBadge.textContent = `${data.orders.length} order(s)`;
            profileBadges.appendChild(ordBadge);

            if (data.alerts && data.alerts.has_delayed_orders) {
                const dBadge = document.createElement('span');
                dBadge.className = 'badge badge-danger';
                dBadge.textContent = 'Delayed Shipment';
                profileBadges.appendChild(dBadge);
            }

            const supportLink = document.createElement('a');
            supportLink.className = 'chip';
            supportLink.href = `${supportBaseUrl}?q=${encodeURIComponent(data.customer_phone)}`;
            supportLink.textContent = 'View Support Tickets →';
            profileBadges.appendChild(supportLink);
        }

        warningsEl.innerHTML = '';
        if (data.alerts && data.alerts.has_delayed_orders) {
            const warn = document.createElement('div');
            warn.className = 'alert alert-danger';
            warn.setAttribute('role', 'status');
            const box = document.createElement('div');
            const strong = document.createElement('strong');
            strong.textContent = 'Delayed Shipment Warning: ';
            box.appendChild(strong);
            box.appendChild(
                document.createTextNode(
                    `Shipped order(s) older than 7 days remain undelivered: ${data.alerts.delayed_order_ids.join(', ')}.`
                )
            );
            warn.appendChild(box);
            warningsEl.appendChild(warn);
        }

        tableBody.innerHTML = '';
        if (data.orders.length === 0) {
            const emptyRow = document.createElement('tr');
            const emptyCell = document.createElement('td');
            emptyCell.colSpan = 7;
            emptyCell.className = 'muted-note';
            emptyCell.textContent = 'No orders found for this customer.';
            emptyRow.appendChild(emptyCell);
            tableBody.appendChild(emptyRow);
            return;
        }

        data.orders.forEach((order) => {
            const tr = document.createElement('tr');
            tr.setAttribute('data-order-row', order.order_id);
            if (data.matched_order_id === order.order_id) {
                tr.classList.add('row-matched');
            }
            if (order.is_delayed) {
                tr.classList.add('row-delayed');
            }

            const tdId = document.createElement('td');
            const strongId = document.createElement('strong');
            strongId.textContent = order.order_id;
            const subItems = document.createElement('div');
            subItems.className = 'cell-sub';
            subItems.textContent = order.items_summary;
            tdId.append(strongId, subItems);

            const tdCust = document.createElement('td');
            tdCust.textContent = order.customer_name;
            const subPhone = document.createElement('div');
            subPhone.className = 'cell-sub';
            subPhone.textContent = order.customer_phone;
            tdCust.appendChild(subPhone);

            const tdDate = document.createElement('td');
            tdDate.textContent = order.order_date;

            const tdStatus = document.createElement('td');
            const statusBadge = document.createElement('span');
            statusBadge.className = `badge badge-${order.status}`;
            statusBadge.textContent = order.status.toUpperCase();
            tdStatus.appendChild(statusBadge);
            if (order.is_delayed) {
                const delayBadge = document.createElement('span');
                delayBadge.className = 'badge badge-danger';
                delayBadge.textContent = `DELAYED (${order.days_in_transit}d)`;
                tdStatus.appendChild(document.createTextNode(' '));
                tdStatus.appendChild(delayBadge);
            }

            const tdCourier = document.createElement('td');
            tdCourier.textContent = order.courier || '—';
            if (order.awb) {
                const subAwb = document.createElement('div');
                subAwb.className = 'cell-sub';
                subAwb.textContent = order.awb;
                tdCourier.appendChild(subAwb);
            }

            const tdAmount = document.createElement('td');
            tdAmount.textContent = `Rs. ${order.total_amount}`;

            const tdSupport = document.createElement('td');
            const link = document.createElement('a');
            link.className = 'chip';
            link.href = `${supportBaseUrl}?q=${encodeURIComponent(order.customer_phone)}&order_id=${encodeURIComponent(order.order_id)}`;
            link.textContent = 'Support & Reply';
            tdSupport.appendChild(link);

            tr.append(tdId, tdCust, tdDate, tdStatus, tdCourier, tdAmount, tdSupport);
            tableBody.appendChild(tr);
        });
    }

    async function performSearch(query, type) {
        loadingEl.classList.remove('hidden');
        errorEl.classList.add('hidden');
        emptyEl.classList.add('hidden');
        searchBtn.disabled = true;
        searchBtn.textContent = 'Searching...';

        try {
            const url = `${searchApiUrl}?q=${encodeURIComponent(query)}&type=${encodeURIComponent(type)}`;
            const resp = await fetch(url);
            const data = await resp.json();
            if (!resp.ok) {
                resultsEl.classList.add('hidden');
                errorEl.textContent = data.error || 'Invalid search request.';
                errorEl.classList.remove('hidden');
                return;
            }
            renderSearchResults(data);
        } catch (err) {
            resultsEl.classList.add('hidden');
            errorEl.textContent = 'Network error while searching orders. Please try again.';
            errorEl.classList.remove('hidden');
        } finally {
            loadingEl.classList.add('hidden');
            searchBtn.disabled = false;
            searchBtn.textContent = 'Search';
        }
    }

    form.addEventListener('submit', (event) => {
        event.preventDefault();
        const q = searchInput.value.trim();
        if (!q) {
            errorEl.textContent = 'Search query cannot be empty.';
            errorEl.classList.remove('hidden');
            return;
        }
        performSearch(q, searchType.value);
    });

    document.querySelectorAll('.quick-lookup-link').forEach((link) => {
        link.addEventListener('click', (event) => {
            event.preventDefault();
            const q = link.getAttribute('data-query') || '';
            const t = link.getAttribute('data-type') || 'auto';
            searchInput.value = q;
            searchType.value = t;
            performSearch(q, t);
            resultsEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
        });
    });
}

function initCustomerSupport() {
    const replyTextarea = document.getElementById('suggested-reply-textarea');
    const statusForms = document.querySelectorAll('.ticket-status-form');
    if (!replyTextarea && statusForms.length === 0) {
        return;
    }

    const replyOrderLabel = document.getElementById('reply-order-label');
    const replyDisclaimer = document.getElementById('reply-disclaimer');
    const resetReplyBtn = document.getElementById('reset-reply-draft-btn');
    const copyReplyBtn = document.getElementById('copy-selected-reply-btn');
    const orderPicker = document.getElementById('support-order-picker');
    const responsesSection = document.getElementById('customer-responses-section');

    let currentOriginalDraft = replyTextarea ? replyTextarea.value : '';

    async function loadSuggestedReply(apiUrl, orderId) {
        if (!apiUrl || !orderId || !replyTextarea) {
            return;
        }
        try {
            const resp = await fetch(`${apiUrl}?order_id=${encodeURIComponent(orderId)}`);
            const data = await resp.json();
            if (resp.ok) {
                replyOrderLabel.textContent = `${data.order_id} (${String(data.status || '').toUpperCase()})`;
                currentOriginalDraft = data.draft_message || '';
                replyTextarea.value = currentOriginalDraft;
                if (replyDisclaimer && data.disclaimer) {
                    replyDisclaimer.textContent = data.disclaimer;
                }
                if (orderPicker) {
                    const hasOpt = Array.from(orderPicker.options).some((opt) => opt.value === data.order_id);
                    if (!hasOpt) {
                        const opt = document.createElement('option');
                        opt.value = data.order_id;
                        opt.textContent = `${data.order_id} (${String(data.status || '').toUpperCase()})`;
                        orderPicker.appendChild(opt);
                    }
                    orderPicker.value = data.order_id;
                }
            }
        } catch (err) {
            // Keep existing draft on network error
        }
    }

    document.querySelectorAll('.support-draft-btn').forEach((btn) => {
        btn.addEventListener('click', async () => {
            const orderId = btn.getAttribute('data-order-id');
            const apiUrl = btn.getAttribute('data-reply-api');
            await loadSuggestedReply(apiUrl, orderId);
            if (responsesSection) {
                responsesSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }
        });
    });

    if (orderPicker) {
        orderPicker.addEventListener('change', () => {
            const orderId = orderPicker.value;
            const apiUrl = orderPicker.getAttribute('data-reply-api');
            if (orderId) {
                loadSuggestedReply(apiUrl, orderId);
            }
        });
    }

    if (resetReplyBtn && replyTextarea) {
        resetReplyBtn.addEventListener('click', () => {
            replyTextarea.value = currentOriginalDraft;
            replyTextarea.focus();
        });
    }

    if (copyReplyBtn && replyTextarea) {
        copyReplyBtn.addEventListener('click', async () => {
            const original = copyReplyBtn.textContent;
            try {
                if (navigator.clipboard && navigator.clipboard.writeText) {
                    await navigator.clipboard.writeText(replyTextarea.value);
                } else {
                    replyTextarea.select();
                    document.execCommand('copy');
                }
                copyReplyBtn.textContent = 'Copied!';
                setTimeout(() => {
                    copyReplyBtn.textContent = original;
                }, 1500);
            } catch (err) {
                copyReplyBtn.textContent = 'Select & Copy';
            }
        });
    }

    statusForms.forEach((form) => {
        form.addEventListener('submit', async (event) => {
            event.preventDefault();
            const ticketId = form.getAttribute('data-ticket-id');
            const select = form.querySelector('select[name="status"]');
            const csrfInput = form.querySelector('input[name="csrfmiddlewaretoken"]');
            const submitBtn = form.querySelector('button[type="submit"]');
            if (!select || !ticketId) return;

            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.textContent = 'Saving...';
            }

            try {
                const resp = await fetch(form.action, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfInput ? csrfInput.value : '',
                    },
                    body: JSON.stringify({ status: select.value }),
                });
                const data = await resp.json();
                if (resp.ok) {
                    const badge = document.querySelector(`[data-ticket-badge="${ticketId}"]`);
                    if (badge) {
                        badge.className = `badge badge-ticket-${data.status}`;
                        badge.textContent = data.status_label;
                    }
                    const openEl = document.getElementById('support-open-tickets');
                    const pendingEl = document.getElementById('support-pending-tickets');
                    const resolvedEl = document.getElementById('support-resolved-tickets');
                    const multiEl = document.getElementById('support-multi-tickets');
                    if (openEl) openEl.textContent = data.ticket_counts.open;
                    if (pendingEl) pendingEl.textContent = data.ticket_counts.pending;
                    if (resolvedEl) resolvedEl.textContent = data.ticket_counts.resolved;
                    if (multiEl) multiEl.textContent = data.multi_open_count;
                }
            } catch (err) {
                form.submit();
            } finally {
                if (submitBtn) {
                    submitBtn.disabled = false;
                    submitBtn.textContent = 'Update';
                }
            }
        });
    });
}
