// API Configuration
const CONFIG_KEY = 'durable-functions-api-url';
let API_URL = localStorage.getItem(CONFIG_KEY) || '';

// DOM Elements
const orderForm = document.getElementById('orderForm');
const orderResult = document.getElementById('orderResult');
const ordersList = document.getElementById('ordersList');
const ordersLoading = document.getElementById('ordersLoading');
const refreshBtn = document.getElementById('refreshBtn');
const configModal = document.getElementById('configModal');
const apiUrlInput = document.getElementById('apiUrlInput');
const saveConfigBtn = document.getElementById('saveConfig');

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    if (!API_URL) {
        showConfigModal();
    } else {
        loadOrders();
    }
});

// Show configuration modal
function showConfigModal() {
    apiUrlInput.value = API_URL;
    configModal.classList.add('show');
}

// Save API configuration
saveConfigBtn.addEventListener('click', () => {
    const url = apiUrlInput.value.trim();
    if (url) {
        // Remove trailing slash if present
        API_URL = url.replace(/\/$/, '');
        localStorage.setItem(CONFIG_KEY, API_URL);
        configModal.classList.remove('show');
        loadOrders();
    }
});

// Allow pressing Enter to save config
apiUrlInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        saveConfigBtn.click();
    }
});

// Handle order form submission
orderForm.addEventListener('submit', async (e) => {
    e.preventDefault();

    if (!API_URL) {
        showConfigModal();
        return;
    }

    const formData = new FormData(orderForm);
    const orderData = {
        customerName: formData.get('customerName'),
        productName: formData.get('productName'),
        quantity: parseInt(formData.get('quantity')),
        price: parseFloat(formData.get('price'))
    };

    const submitBtn = orderForm.querySelector('button[type="submit"]');
    submitBtn.disabled = true;
    submitBtn.textContent = 'Submitting...';

    // Fire and forget - don't wait for response (durable function will timeout anyway)
    fetch(`${API_URL}/orders`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(orderData)
    }).catch(() => {}); // Ignore errors

    // Immediately show success and reset
    showResult('success', 'Order submitted!');
    orderForm.reset();
    submitBtn.disabled = false;
    submitBtn.textContent = 'Submit Order';
});

// Show result message
function showResult(type, message) {
    orderResult.className = `result ${type}`;
    orderResult.textContent = message;
    orderResult.classList.remove('hidden');

    // Auto-hide after 5 seconds
    setTimeout(() => {
        orderResult.classList.add('hidden');
    }, 5000);
}

// Load orders
async function loadOrders() {
    if (!API_URL) {
        showConfigModal();
        return;
    }

    ordersLoading.classList.remove('hidden');
    ordersList.innerHTML = '';

    try {
        const response = await fetch(`${API_URL}/orders`);
        const data = await response.json();

        ordersLoading.classList.add('hidden');

        if (data.orders && data.orders.length > 0) {
            renderOrders(data.orders);
        } else {
            ordersList.innerHTML = '<div class="empty-state"><p>No orders yet. Create your first order above!</p></div>';
        }
    } catch (error) {
        console.error('Error loading orders:', error);
        ordersLoading.classList.add('hidden');
        ordersList.innerHTML = '<div class="empty-state"><p>Failed to load orders. <a href="#" onclick="showConfigModal(); return false;">Check API configuration</a></p></div>';
    }
}

// Render orders table
function renderOrders(orders) {
    const table = document.createElement('table');
    table.className = 'orders-table';
    table.innerHTML = `
        <thead>
            <tr>
                <th>Order ID</th>
                <th>Customer</th>
                <th>Product</th>
                <th>Qty</th>
                <th>Price</th>
                <th>Status</th>
                <th>Actions</th>
            </tr>
        </thead>
        <tbody>
            ${orders.map(order => `
                <tr>
                    <td title="${order.orderId}">${order.orderId.substring(0, 8)}...</td>
                    <td>${escapeHtml(order.customerName)}</td>
                    <td>${escapeHtml(order.productName)}</td>
                    <td>${order.quantity}</td>
                    <td>$${parseFloat(order.price).toFixed(2)}</td>
                    <td><span class="status-badge status-${order.status}">${formatStatus(order.status)}</span></td>
                    <td class="action-buttons">
                        ${order.status === 'awaiting_approval' ? `
                            <button class="btn btn-success btn-sm" onclick="approveOrder('${order.orderId}')">Approve</button>
                            <button class="btn btn-danger btn-sm" onclick="rejectOrder('${order.orderId}')">Reject</button>
                        ` : '-'}
                    </td>
                </tr>
            `).join('')}
        </tbody>
    `;
    ordersList.appendChild(table);
}

// Format status for display
function formatStatus(status) {
    const statusMap = {
        'pending_approval': 'Pending',
        'awaiting_approval': 'Awaiting Approval',
        'approved': 'Approved',
        'rejected': 'Rejected',
        'processed': 'Processed',
        'cancelled': 'Cancelled'
    };
    return statusMap[status] || status;
}

// Escape HTML to prevent XSS
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Approve order
async function approveOrder(orderId) {
    await handleOrderAction(orderId, 'approve');
}

// Reject order
async function rejectOrder(orderId) {
    await handleOrderAction(orderId, 'reject');
}

// Handle order action (approve/reject)
async function handleOrderAction(orderId, action) {
    const buttons = document.querySelectorAll('.action-buttons button');
    buttons.forEach(btn => btn.disabled = true);

    try {
        const response = await fetch(`${API_URL}/orders/${orderId}/${action}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            }
        });

        const result = await response.json();

        if (response.ok) {
            showResult('success', `Order ${action}d successfully!`);
            // Reload orders to show updated status
            setTimeout(loadOrders, 1000);
        } else {
            showResult('error', result.error || `Failed to ${action} order`);
            buttons.forEach(btn => btn.disabled = false);
        }
    } catch (error) {
        console.error(`Error ${action}ing order:`, error);
        showResult('error', `Failed to ${action} order. Please try again.`);
        buttons.forEach(btn => btn.disabled = false);
    }
}

// Refresh orders
refreshBtn.addEventListener('click', loadOrders);

// Auto-refresh every 10 seconds
setInterval(() => {
    if (API_URL && !configModal.classList.contains('show')) {
        loadOrders();
    }
}, 10000);

// Make showConfigModal available globally
window.showConfigModal = showConfigModal;
