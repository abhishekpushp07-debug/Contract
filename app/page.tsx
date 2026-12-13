import { search, statePaths } from "../lib/search";
import Discovery from "./discovery";

export default function Home() {
  return <Discovery initial={search({})} statePaths={statePaths} />;
}
