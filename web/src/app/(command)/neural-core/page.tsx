import Link from "next/link";
import { NeuralCore } from "@/components/neural-core";
import { PageHeader } from "@/components/ui";

export default function NeuralCorePage() {
  return <>
    <PageHeader code="INT / 04" title="Neural Core" description="Mapa 2D das entidades e fluxos descritos na documentação do ecossistema." actions={<Link className="button button-secondary" href="/qg3d">Abrir QG 3D</Link>} />
    <NeuralCore />
  </>;
}
