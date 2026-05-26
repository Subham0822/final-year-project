'use client';

import dynamic from "next/dynamic";

const VoltwayApp = dynamic(() => import("./App"), {
  ssr: false
});

export default function VoltwayClient() {
  return <VoltwayApp />;
}
