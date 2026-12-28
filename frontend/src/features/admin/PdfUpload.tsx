import { useMutation } from '@tanstack/react-query'
import { useId, useState } from 'react'

import { uploadPdf } from '@/api/admin'

import { adminErrorMessage } from './errors'
import { checkPdf } from './validation'

/** API-28: uploads as soon as a file is chosen and hands back its file key. */
export function PdfUpload({
  error,
  onUploaded,
  onBusy,
}: {
  error?: string
  onUploaded: (fileKey: string) => void
  onBusy: (busy: boolean) => void
}) {
  const id = useId()
  const [problem, setProblem] = useState<string>()
  const [noText, setNoText] = useState(false)
  const upload = useMutation({
    mutationFn: uploadPdf,
    onMutate: () => onBusy(true),
    onSuccess: (stored) => {
      setNoText(stored.text_chars === 0)
      onUploaded(stored.file_key)
    },
    onSettled: () => onBusy(false),
  })

  function choose(file: File | undefined) {
    onUploaded('')
    setNoText(false)
    upload.reset()
    const found = file ? checkPdf(file) : undefined
    setProblem(found)
    if (file && !found) upload.mutate(file)
  }

  const message = problem ?? (upload.isError ? adminErrorMessage(upload.error) : error)
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-ink">
        PDF file (10 MiB or smaller)
      </label>
      <input
        id={id}
        type="file"
        accept="application/pdf,.pdf"
        disabled={upload.isPending}
        onChange={(e) => choose(e.target.files?.[0])}
        className="block text-sm"
      />
      {upload.isPending && <p role="status">Uploading…</p>}
      {upload.isSuccess && (
        <p role="status" className="text-sm text-success">
          PDF uploaded. Save the material to attach it.
        </p>
      )}
      {upload.isSuccess && noText && (
        <p role="status" className="text-sm text-muted">
          No text could be read from this PDF (it may be a scan), so search and the assistant cannot
          use it. Students can still open it.
        </p>
      )}
      {message && (
        <p role="alert" className="text-sm text-error">
          {message}
        </p>
      )}
    </div>
  )
}
