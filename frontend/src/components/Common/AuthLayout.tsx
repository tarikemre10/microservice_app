import { Appearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"

export function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-svh lg:grid-cols-2">
      <div className="relative hidden overflow-hidden bg-[#104d40] text-[#fff6df] lg:flex lg:flex-col lg:justify-between p-[5vw] pb-0">
        <div className="relative z-10">
          <Logo className="[&_span]:text-[#fff6df]" asLink={false} />
          <p className="mt-12 font-serif text-[clamp(3rem,5vw,6rem)] leading-[1.02] tracking-[-.05em]">
            Mahallenin lezzeti,
            <br />
            <em className="text-[#ffcf83]">kapında.</em>
          </p>
        </div>
        <img
          src="/pizza.svg"
          alt=""
          className="w-full max-w-[66vh] self-center -mb-[9%] mt-6"
        />
        <div className="gingham absolute inset-x-0 bottom-0 h-7" />
      </div>
      <div className="flex flex-col gap-6 p-6 md:p-10 bg-card">
        <div className="flex items-center justify-between">
          <Logo className="lg:invisible" asLink={false} />
          <Appearance />
        </div>
        <div className="flex flex-1 items-center justify-center pb-8">
          <div className="auth-form w-full max-w-sm">
            <div className="mb-7 relative isolate overflow-hidden bg-[#104d40] rounded-2xl p-5 lg:hidden">
              <p className="font-serif text-2xl leading-tight tracking-tight text-[#fff6df]">
                Mahallenin lezzeti,
                <br />
                <em className="text-[#ffcf83]">kapında.</em>
              </p>
              <img
                src="/pizza.svg"
                alt=""
                className="absolute -right-12 -top-2 -z-10 w-36 max-[355px]:hidden"
              />
            </div>
            {children}
          </div>
        </div>
      </div>
    </div>
  )
}
