import { useState } from 'react'
import { Alert, Button } from './ui'

export function Onboarding() {
  return (
    <div>
      <Button variant="ghost" onClick={() => {}}>
        Onboarding
      </Button>
      <Alert tone="info" title="Bienvenue dans NEMESIS">
        NEMESIS est configuré en mode local. Vos fichiers, règles et données restent sur votre ordinateur.
        Le tri, la surveillance, les règles, les rapports PDF/Excel, les notifications et l'historique fonctionnent sans IA.
      </Alert>
    </div>
  )
}