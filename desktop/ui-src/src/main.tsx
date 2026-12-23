import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App'

const container = document.getElementById('root')
if (!container) {
  throw new Error("Élément racine #root introuvable dans index.html")
}

createRoot(container).render(<App />)
