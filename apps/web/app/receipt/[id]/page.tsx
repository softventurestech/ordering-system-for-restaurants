import Receipt from "./receipt";
export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return <Receipt id={(await params).id} />;
}
