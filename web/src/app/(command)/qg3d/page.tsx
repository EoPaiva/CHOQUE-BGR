import Link from "next/link";
import { Qg3d } from "@/components/qg3d";
import { PageHeader } from "@/components/ui";

export default function Qg3dPage() {
  return <>
    <PageHeader code="INT / 05" title="QG 3D" description="Sala de comando 3D demonstrativa baseada nos módulos documentados." actions={<Link className="button button-secondary" href="/neural-core">Abrir Neural Core</Link>} />
    <Qg3d />
  </>;
}
