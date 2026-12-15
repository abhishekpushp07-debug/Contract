import { connection } from "next/server";
import { current, live } from "../lib/search";
import Discovery from "./discovery";

export default async function Home() {
  // A live edition renders per request. Sample and local builds stay prerendered.
  if (live) await connection();
  const { search, statePaths } = current();
  return <Discovery initial={search({})} statePaths={statePaths} />;
}
