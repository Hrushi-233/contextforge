import { Alert, AlertDescription } from '@/components/ui/alert'
import { ApiError } from '@/lib/api'

/** Render an unknown thrown value as an error banner. */
export function ErrorBanner({ error, className }: { error: unknown; className?: string }) {
  if (!error) return null
  const msg =
    error instanceof ApiError
      ? `HTTP ${error.status}: ${error.message}`
      : error instanceof Error
        ? error.message
        : String(error)
  return (
    <Alert className={className}>
      <AlertDescription className="text-destructive">{msg}</AlertDescription>
    </Alert>
  )
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return `HTTP ${error.status}: ${error.message}`
  if (error instanceof Error) return error.message
  return String(error)
}
