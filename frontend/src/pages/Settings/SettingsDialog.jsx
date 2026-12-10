import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { X } from 'lucide-react';
import AgentEditor from '../../components/AgentView/AgentEditor';
import Settings from './Settings';
import './SettingsDialog.css';

export default function SettingsDialog() {
  const [editorOpen, setEditorOpen] = useState(false);
  const dialogRef = useRef(null);
  const navigate = useNavigate();
  useEffect(() => {
    const dialog = dialogRef.current;
    const previousFocus = document.activeElement;
    dialog.showModal();
    return () => {
      dialog.close();
      previousFocus?.focus();
    };
  }, []);
  const close = () => navigate('/');
  return (
    <dialog ref={dialogRef} className="settings-dialog" aria-label="Settings" onCancel={(event) => { event.preventDefault(); close(); }} onClick={(event) => { if (event.target === event.currentTarget) close(); }}>
      <div className="settings-dialog-inner">
        <button className="settings-dialog-close" onClick={close} aria-label="Close settings"><X size={20} /></button>
        <button type="button" className="settings-create-agent agent-button-secondary"
          onClick={() => setEditorOpen(true)}>Create agent</button>
        <Settings />
        {editorOpen && <AgentEditor onClose={() => setEditorOpen(false)} />}
      </div>
    </dialog>
  );
}
