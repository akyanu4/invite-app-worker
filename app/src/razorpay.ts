export type RazorpayResult = { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string };
/** Online payment opens in the website; the phone app keeps using UPI. */
export const razorpayAvailable = false;
export async function openRazorpay(_o: { key_id: string; razorpay_order_id: string; amount: number; name: string }): Promise<RazorpayResult | null> {
  return null;
}
