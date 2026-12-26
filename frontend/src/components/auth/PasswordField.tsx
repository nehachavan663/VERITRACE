import { Eye, EyeOff } from 'lucide-react'
import { useState } from 'react'

import { AuthField } from '@/components/auth/AuthField'
import type { AuthFieldProps } from '@/components/auth/AuthField'

type PasswordFieldProps = Omit<AuthFieldProps, 'type' | 'trailing'>

export function PasswordField(props: PasswordFieldProps) {
  const [visible, setVisible] = useState(false)

  return (
    <AuthField
      {...props}
      type={visible ? 'text' : 'password'}
      trailing={
        <button
          type="button"
          onClick={() => setVisible((current) => !current)}
          aria-label={visible ? 'Hide password' : 'Show password'}
          aria-pressed={visible}
          title={visible ? 'Hide password' : 'Show password'}
          className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-ink-muted/75 transition-all duration-200 hover:bg-ink/[0.06] hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-brand active:scale-95"
        >
          {visible ? (
            <EyeOff className="h-4 w-4" aria-hidden="true" />
          ) : (
            <Eye className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      }
    />
  )
}
