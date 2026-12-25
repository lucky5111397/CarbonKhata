import * as React from 'react'
import { Toaster as Sonner, toast } from 'sonner'
import { useTheme } from '@/lib/theme'

type ToasterProps = React.ComponentProps<typeof Sonner>

function Toaster({ ...props }: ToasterProps) {
  const { resolvedTheme } = useTheme()
  return (
    <Sonner
      theme={resolvedTheme}
      position="bottom-right"
      richColors
      closeButton
      toastOptions={{
        classNames: {
          toast:
            'group toast bg-card text-foreground border border-border shadow-md rounded-xl text-sm',
          description: 'text-muted-foreground text-xs',
          actionButton: 'bg-primary text-primary-foreground rounded-md text-xs font-medium',
          cancelButton: 'bg-muted text-muted-foreground rounded-md text-xs font-medium',
        },
      }}
      {...props}
    />
  )
}

export { Toaster, toast }
