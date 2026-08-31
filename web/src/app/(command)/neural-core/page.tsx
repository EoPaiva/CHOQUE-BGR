import { NeuralCore } from "@/components/neural-core";
import { PageHeader } from "@/components/ui";

export default function NeuralCorePage() {
  return <>
    <PageHeader code="INT / 04" title="Neural Core" description="Fluxo demonstrativo entre domínio, Site, API, banco, outbox e Bot Discord." />
    <NeuralCore />
  </>;
}
