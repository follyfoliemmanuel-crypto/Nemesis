import { createRoot } from 'react-dom/client'
import './index.css'
import { AdminApp } from './admin/AdminApp'

const container = document.getElementById('root')
if (!container) {
  throw new Error("Élément racine #root introuvable dans admin.html")
}

createRoot(container).render(<AdminApp />)
