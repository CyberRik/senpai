import { cookies } from "next/headers";

export async function currentEmployeeId(): Promise<string | undefined> {
  const c = await cookies();
  return c.get("senpai.emp")?.value;
}
