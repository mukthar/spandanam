// Times are stored in UTC and shown in Kerala's timezone, wherever the server or reader is.
const formatter = new Intl.DateTimeFormat("ml-IN", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});

export function formatPublishedAt(iso: string): string {
  return formatter.format(new Date(iso));
}
