import { toast } from "sonner"

const useCustomToast = () => {
  const showSuccessToast = (description: string) => {
    toast.success("Başarılı", { description })
  }

  const showErrorToast = (description: string) => {
    toast.error("Bir sorun oluştu", { description })
  }

  return { showSuccessToast, showErrorToast }
}

export default useCustomToast
