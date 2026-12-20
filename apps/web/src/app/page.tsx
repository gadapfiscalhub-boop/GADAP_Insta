import { MODULE_COPY } from "@gadap/shared";
import { redirect } from "next/navigation";

export default function HomePage() {
  redirect(MODULE_COPY.access.loginPath);
}
