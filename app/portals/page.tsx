import type { Metadata } from "next";
import Directory from "./directory";

export const metadata: Metadata = {
  title: "contract · Tender portals",
  description: "Find Indian public procurement portals and notice boards by area, sector or group."
};

export default function Portals() {
  return <Directory/>;
}
