export const ADMIN_ORDER_WHATSAPP_NUMBER = '919305616979';

/**
 * Formats a placed order with full customer, item, and total details for WhatsApp.
 */
export const formatOrderWhatsAppMessage = (order) => {
  if (!order) return '';

  const orderDate = order.created_at
    ? new Date(order.created_at).toLocaleString('en-IN', {
        timeZone: 'Asia/Kolkata',
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        hour12: true,
      })
    : '';

  const items = Array.isArray(order.items) ? order.items : [];
  const totalQty =
    order.total_items ??
    items.reduce((sum, item) => sum + Number(item.quantity || 0), 0);

  const itemLines = items.map((item, index) => {
    const specs = [];
    if (item.variant_name) {
      specs.push(item.variant_name);
    } else if (item.gsm) {
      specs.push(`${item.gsm} GSM`);
    }
    if (item.size) specs.push(`Size: ${item.size}`);
    if (item.unit_packing) specs.push(item.unit_packing);

    const specText = specs.length > 0 ? ` (${specs.join(', ')})` : '';
    const unitPrice = parseFloat(item.price || 0).toFixed(2);
    const itemTotal = parseFloat(item.item_total || 0).toFixed(2);

    return `${index + 1}. *${item.product_name}*${specText}\n   Qty: ${item.quantity} x ₹${unitPrice} = *₹${itemTotal}*`;
  });

  const lines = [
    '*New Order — R.P. Enterprises*',
    '',
    `*Order ID:* #${order.order_number}`,
    ...(orderDate ? [`*Date:* ${orderDate}`] : []),
    `*Status:* ${order.status_display || order.status || 'Pending'}`,
    '',
    `*Customer:* ${order.customer_name || 'N/A'}`,
    `*Mobile:* ${order.customer_mobile || 'N/A'}`,
    `*Address:* ${order.customer_address || 'N/A'}`,
    '',
    `*Order Items (${totalQty} qty):*`,
    ...(itemLines.length > 0 ? itemLines : ['No items listed']),
    '',
    `*Total Amount:* ₹${parseFloat(order.total_amount || 0).toFixed(2)}`,
  ];

  return lines.join('\n');
};

/**
 * Builds the wa.me click-to-chat URL targeting 919305616979 with pre-filled order details.
 */
export const buildOrderWhatsAppUrl = (order) => {
  const message = formatOrderWhatsAppMessage(order);
  return `https://wa.me/${ADMIN_ORDER_WHATSAPP_NUMBER}?text=${encodeURIComponent(message)}`;
};
