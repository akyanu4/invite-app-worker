/** Opens Razorpay's checkout in a page on the web. Resolves with the signed result, or null when the person closes it. */
declare const document: any;
declare const window: any;
export type RazorpayResult = { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string };

export const razorpayAvailable = true;

function loadScript(): Promise<void> {
  return new Promise((resolve, reject) => {
    if (window.Razorpay) return resolve();
    const el = document.createElement('script');
    el.src = 'https://checkout.razorpay.com/v1/checkout.js';
    el.onload = () => resolve();
    el.onerror = () => reject(new Error('Could not load the payment window. Check your connection.'));
    document.head.appendChild(el);
  });
}

export async function openRazorpay(o: { key_id: string; razorpay_order_id: string; amount: number; name: string }): Promise<RazorpayResult | null> {
  await loadScript();
  return new Promise((resolve) => {
    const rz = new window.Razorpay({
      key: o.key_id,
      order_id: o.razorpay_order_id,
      amount: o.amount,
      currency: 'INR',
      name: o.name,
      description: 'Invitation video',
      theme: { color: '#7A1F3D' },
      handler: (r: RazorpayResult) => resolve(r),
      modal: { ondismiss: () => resolve(null) },
    });
    rz.open();
  });
}
