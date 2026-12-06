import Image from "next/image";

export function BrandHeader() {
  return (
    <div className="flex min-w-0 flex-col gap-[0.35rem]">
      <Image
        src="/images/sprpta-logo.png"
        alt="SPRPTA"
        width={400}
        height={103}
        priority
        className="h-[3.4rem] w-auto self-start"
      />
      <div className="text-[0.86rem] font-medium leading-[1.3] text-slate-muted">
        Complaint &amp; Recommendation Management System
      </div>
    </div>
  );
}
