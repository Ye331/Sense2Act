import { useState } from 'react'
import { Dialog } from '@base-ui/react/dialog'
import { Icon } from './Icon'

export function ConfirmDialog({ title, description, confirmLabel, reasonRequired = false, busy = false, error = '', onClose, onConfirm }: {
  title: string; description: string; confirmLabel: string; reasonRequired?: boolean;
  busy?: boolean; error?: string; onClose: () => void; onConfirm: (reason: string) => void
}) {
  const [reason, setReason] = useState('')
  return <Dialog.Root open onOpenChange={open => { if (!open && !busy) onClose() }}>
    <Dialog.Portal>
      <Dialog.Backdrop className="modal-backdrop base-backdrop" />
      <Dialog.Popup className="modal confirmation-modal base-popup">
        <div className="modal-header">
          <div><Dialog.Title>{title}</Dialog.Title><Dialog.Description>{description}</Dialog.Description></div>
          <Dialog.Close className="icon-button" aria-label="关闭确认" disabled={busy}><Icon name="close"/></Dialog.Close>
        </div>
        {(reasonRequired || error) && <div className="confirmation-body">{reasonRequired && <label className="field"><span>忽略原因 *</span><textarea aria-label="忽略原因" autoFocus rows={3} value={reason} onChange={event => setReason(event.target.value)} placeholder="说明暂不跟进此信号的原因"/></label>}{error && <p className="form-error" role="alert">{error}</p>}</div>}
        <div className="modal-footer"><button className="button button-secondary" disabled={busy} onClick={onClose}>取消</button><button className="button button-danger" disabled={busy || (reasonRequired && !reason.trim())} onClick={() => onConfirm(reason.trim())}>{busy ? '正在处理…' : confirmLabel}</button></div>
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>
}
