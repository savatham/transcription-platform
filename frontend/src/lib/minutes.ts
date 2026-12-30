const rupees = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

export const formatPrice = (price: number) => rupees.format(price);

export const countMinutes = (minutes: number) =>
  minutes === 1 ? "1 minute" : `${minutes.toLocaleString("en")} minutes`;
