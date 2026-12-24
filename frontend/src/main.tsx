import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { registerSW } from 'virtual:pwa-register';
import { EnergyInfinityApp } from './ei/EnergyInfinityApp';
import './index.css';

registerSW({ immediate: true });

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <EnergyInfinityApp />
  </StrictMode>,
);
