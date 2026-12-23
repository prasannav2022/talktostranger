import "./style.css";
import "./hub.css";
export const metadata = {
  title: "VibeTalk · Voice matching",
  description: "Find someone to talk to, one conversation at a time.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
