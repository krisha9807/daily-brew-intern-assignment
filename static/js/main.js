document.addEventListener('DOMContentLoaded', () => {
    const currentPath = window.location.pathname;
    document.querySelectorAll('.nav-link').forEach((link) => {
        if (link.getAttribute('href') === currentPath) {
            link.classList.add('active');
        }
    });

    initBrewBuddy();
    initOrderTracking();
});

function initBrewBuddy() {
    const form = document.getElementById('brew-buddy-form');
    if (!form) {
        return;
    }

    const questionInput = document.getElementById('question-input');
    const approachSelect = document.getElementById('approach-select');
    const submitBtn = document.getElementById('ask-submit-btn');
    const answerSection = document.getElementById('answer-section');
    const answerText = document.getElementById('answer-text');
    const resultMode = document.getElementById('result-mode');
    const inputTokensEl = document.getElementById('metric-input-tokens');
    const outputTokensEl = document.getElementById('metric-output-tokens');
    const latencyEl = document.getElementById('metric-latency');
    const retrievedList = document.getElementById('retrieved-list');

    document.querySelectorAll('.chip[data-sample]').forEach((chip) => {
        chip.addEventListener('click', () => {
            questionInput.value = chip.getAttribute('data-sample') || '';
            questionInput.focus();
        });
    });

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const question = questionInput.value.trim();
        if (!question) {
            return;
        }

        const askUrl = form.getAttribute('data-ask-url');
        const csrfInput = form.querySelector('input[name="csrfmiddlewaretoken"]');
        const csrfToken = csrfInput ? csrfInput.value : '';

        submitBtn.disabled = true;
        submitBtn.textContent = 'Thinking...';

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
                }),
            });

            const data = await response.json();
            answerSection.classList.remove('hidden');
            const detailText = data.mode === 'API_ERROR' && data.error ? `\n\nDetails: ${data.error}` : '';
            answerText.textContent = (data.answer || data.error || 'No response received.') + detailText;
            resultMode.textContent = data.mode || 'UNKNOWN';
            inputTokensEl.textContent = data.input_tokens !== null && data.input_tokens !== undefined ? data.input_tokens : 'N/A';
            outputTokensEl.textContent = data.output_tokens !== null && data.output_tokens !== undefined ? data.output_tokens : 'N/A';
            latencyEl.textContent = data.latency_ms !== undefined ? `${data.latency_ms} ms` : 'N/A';

            retrievedList.innerHTML = '';
            const entries = Array.isArray(data.retrieved_entries) ? data.retrieved_entries : [];
            if (entries.length === 0) {
                const li = document.createElement('li');
                li.textContent = 'None';
                retrievedList.appendChild(li);
            } else {
                entries.forEach((entry) => {
                    const li = document.createElement('li');
                    const code = document.createElement('code');
                    code.textContent = entry.id;
                    li.appendChild(code);
                    li.appendChild(document.createTextNode(` — ${entry.title}`));
                    retrievedList.appendChild(li);
                });
            }
        } catch (err) {
            answerSection.classList.remove('hidden');
            resultMode.textContent = 'ERROR';
            answerText.textContent = 'Request failed. Please try again.';
        } finally {
            submitBtn.disabled = false;
            submitBtn.textContent = 'Ask Brew Buddy';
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
    const customerMeta = document.getElementById('customer-match-meta');
    const orderCountBadge = document.getElementById('customer-order-count');
    const warningsEl = document.getElementById('customer-warnings');
    const tableBody = document.getElementById('orders-table-body');
    const replyOrderLabel = document.getElementById('reply-order-label');
    const replyTextarea = document.getElementById('suggested-reply-textarea');
    const replyDisclaimer = document.getElementById('reply-disclaimer');
    const copyReplyBtn = document.getElementById('copy-selected-reply-btn');
    const ticketsContainer = document.getElementById('tickets-list-container');

    const searchApiUrl = form.getAttribute('data-search-api');
    const replyApiUrl = form.getAttribute('data-reply-api');

    function setReplyDraft(orderId, status, draftMessage, disclaimer) {
        replyOrderLabel.textContent = `${orderId} (${String(status || '').toUpperCase()})`;
        replyTextarea.value = draftMessage || '';
        if (disclaimer) {
            replyDisclaimer.textContent = disclaimer;
        }
    }

    async function loadSuggestedReply(orderId) {
        if (!replyApiUrl || !orderId) {
            return;
        }
        try {
            const url = `${replyApiUrl}?order_id=${encodeURIComponent(orderId)}`;
            const resp = await fetch(url);
            const data = await resp.json();
            if (resp.ok) {
                setReplyDraft(data.order_id, data.status, data.draft_message, data.disclaimer);
            }
        } catch (err) {
            // Keep existing draft if fetch fails
        }
    }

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

        customerHeading.textContent = `${data.customer_name || 'Customer'} (${data.customer_phone})`;
        const matchedSuffix = data.matched_order_id ? ` · Order ${data.matched_order_id}` : '';
        customerMeta.textContent = `Matched via ${data.resolved_by}${matchedSuffix}`;
        orderCountBadge.textContent = `${data.orders.length} order(s)`;

        warningsEl.innerHTML = '';
        if (data.alerts && data.alerts.has_delayed_orders) {
            const warn = document.createElement('div');
            warn.className = 'alert alert-danger';
            warn.setAttribute('role', 'status');
            warn.textContent = `Delayed Shipment Warning: Shipped order(s) older than 7 days remain undelivered: ${data.alerts.delayed_order_ids.join(', ')}.`;
            warningsEl.appendChild(warn);
        }
        if (data.alerts && data.alerts.multiple_open_tickets) {
            const warn = document.createElement('div');
            warn.className = 'alert alert-warning';
            warn.setAttribute('role', 'status');
            warn.textContent = `Multiple Open Tickets Warning: This customer currently has ${data.alerts.open_ticket_count} open support tickets.`;
            warningsEl.appendChild(warn);
        }

        tableBody.innerHTML = '';
        data.orders.forEach((order) => {
            const tr = document.createElement('tr');
            if (data.matched_order_id === order.order_id) {
                tr.classList.add('row-matched');
            }

            const tdId = document.createElement('td');
            const strongId = document.createElement('strong');
            strongId.textContent = order.order_id;
            const subItems = document.createElement('div');
            subItems.className = 'cell-sub';
            subItems.textContent = order.items_summary;
            tdId.appendChild(strongId);
            tdId.appendChild(subItems);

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

            const tdAction = document.createElement('td');
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'chip select-reply-btn';
            btn.setAttribute('data-order-id', order.order_id);
            btn.textContent = 'Draft Reply';
            btn.addEventListener('click', () => {
                if (order.suggested_reply) {
                    setReplyDraft(
                        order.order_id,
                        order.status,
                        order.suggested_reply.draft_message,
                        order.suggested_reply.disclaimer
                    );
                } else {
                    loadSuggestedReply(order.order_id);
                }
            });
            tdAction.appendChild(btn);

            tr.append(tdId, tdCust, tdDate, tdStatus, tdCourier, tdAmount, tdAction);
            tableBody.appendChild(tr);
        });

        const initialOrder =
            data.orders.find((o) => o.order_id === data.matched_order_id) || data.orders[0];
        if (initialOrder && initialOrder.suggested_reply) {
            setReplyDraft(
                initialOrder.order_id,
                initialOrder.status,
                initialOrder.suggested_reply.draft_message,
                initialOrder.suggested_reply.disclaimer
            );
        }

        ticketsContainer.innerHTML = '';
        if (!data.tickets || data.tickets.length === 0) {
            const p = document.createElement('p');
            p.className = 'muted-note';
            p.textContent = 'No support tickets found for this customer.';
            ticketsContainer.appendChild(p);
        } else {
            const grid = document.createElement('div');
            grid.className = 'ticket-cards';
            data.tickets.forEach((ticket) => {
                const card = document.createElement('article');
                card.className = 'ticket-card';

                const top = document.createElement('div');
                top.className = 'ticket-top';
                const idEl = document.createElement('strong');
                idEl.textContent = ticket.ticket_id;
                const badge = document.createElement('span');
                badge.className = `badge badge-ticket-${ticket.status}`;
                badge.textContent = ticket.status.toUpperCase();
                top.append(idEl, badge);
                if (ticket.order_id) {
                    const ordSpan = document.createElement('span');
                    ordSpan.className = 'cell-sub';
                    ordSpan.textContent = `Order: ${ticket.order_id}`;
                    top.appendChild(ordSpan);
                }
                const dateSpan = document.createElement('span');
                dateSpan.className = 'cell-sub';
                dateSpan.textContent = ticket.created_at;
                top.appendChild(dateSpan);

                const subj = document.createElement('p');
                subj.className = 'ticket-subject';
                const subjStrong = document.createElement('strong');
                subjStrong.textContent = ticket.subject;
                subj.appendChild(subjStrong);

                card.append(top, subj);
                if (ticket.description) {
                    const desc = document.createElement('p');
                    desc.className = 'cell-sub';
                    desc.textContent = ticket.description;
                    card.appendChild(desc);
                }
                grid.appendChild(card);
            });
            ticketsContainer.appendChild(grid);
        }
    }

    async function performSearch(query, type) {
        loadingEl.classList.remove('hidden');
        errorEl.classList.add('hidden');
        emptyEl.classList.add('hidden');
        searchBtn.disabled = true;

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

    document.querySelectorAll('.select-reply-btn[data-order-id]').forEach((btn) => {
        btn.addEventListener('click', () => {
            loadSuggestedReply(btn.getAttribute('data-order-id'));
        });
    });

    document.querySelectorAll('.quick-lookup-link').forEach((link) => {
        link.addEventListener('click', (event) => {
            event.preventDefault();
            const q = link.getAttribute('data-query') || '';
            const t = link.getAttribute('data-type') || 'auto';
            searchInput.value = q;
            searchType.value = t;
            performSearch(q, t);
        });
    });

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
}
