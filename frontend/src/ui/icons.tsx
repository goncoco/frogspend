/**
 * Iconos de trazo dibujados para la app (guía: Iconos). Rejilla 24, trazo 1,8, currentColor.
 * Los trazados son constantes del código, nunca datos: por eso se inyectan como SVG.
 */
const PATHS: Record<string, string> = {
  super: '<path d="M4 10h16l-1.6 9H5.6z"/><path d="M8.5 10 11 4.5M15.5 10 13 4.5"/>',
  "comer-fuera": '<path d="M6 3v5a2 2 0 0 0 4 0V3M8 10v11"/><path d="M17 21V3c-2.2 1-3.5 4-3.5 7.5 0 1.6.8 2.5 3.5 2.5"/>',
  ocio: '<path d="M3.5 7h17v3a2 2 0 0 0 0 4v3h-17v-3a2 2 0 0 0 0-4z"/><path d="M14.5 7v2M14.5 11v2M14.5 15v2"/>',
  coche: '<path d="M3.5 16.5V12l2.2-5h12.6l2.2 5v4.5z"/><path d="M3.5 12h17"/><circle cx="7.5" cy="16.5" r="1.8"/><circle cx="16.5" cy="16.5" r="1.8"/>',
  transporte: '<rect x="6" y="3" width="12" height="14" rx="3"/><path d="M6 10.5h12M9 17l-2 4M15 17l2 4"/><circle cx="9.5" cy="14" r=".6"/><circle cx="14.5" cy="14" r=".6"/>',
  piso: '<path d="M5 21V6l7-3 7 3v15M3 21h18"/><path d="M9 9.5h1.5M13.5 9.5H15M9 13.5h1.5M13.5 13.5H15M10.5 21v-4h3v4"/>',
  viajes: '<rect x="4" y="8" width="16" height="12" rx="2"/><path d="M9 8V5h6v3M9 8v12M15 8v12"/>',
  regalos: '<rect x="4.5" y="10" width="15" height="10" rx="1"/><path d="M3 7h18v3H3zM12 7v13"/><path d="M12 7C11 3.5 7 3.5 7.5 6 8 7 12 7 12 7M12 7c1-3.5 5-3.5 4.5-1C16 7 12 7 12 7"/>',
  suscripciones: '<path d="M5 11a7 7 0 0 1 12.5-4.3M19 13a7 7 0 0 1-12.5 4.3"/><path d="M18 3v4h-4M6 21v-4h4"/>',
  compras: '<path d="M5.5 8h13l-1 13h-11z"/><path d="M9 10V7a3 3 0 0 1 6 0v3"/>',
  salud: '<path d="M9 3.5h6v5.5h5.5v6H15v5.5H9V15H3.5V9H9z"/>',
  otros: '<circle cx="6" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="18" cy="12" r="1.6"/>',
  nomina: '<rect x="3" y="7.5" width="18" height="12" rx="2"/><path d="M8.5 7.5V5h7v2.5M3 13h18"/>',
  alquiler: '<circle cx="7.5" cy="12" r="4"/><path d="M11.5 12H21M18 12v3.5M21 12v3"/>',
  "otros-ingresos": '<path d="M12 3v11M7.5 9.5 12 14l4.5-4.5M4 16v4h16v-4"/>',
  movimiento: '<path d="M4 8h15M15 4l4 4-4 4M20 16H5M9 12l-4 4 4 4"/>',
  // Paso 6b-2: iconos que se pueden elegir para una categoría
  huella: '<circle cx="12" cy="15.5" r="3.5"/><circle cx="6" cy="10" r="1.8"/><circle cx="18" cy="10" r="1.8"/><circle cx="9" cy="5.5" r="1.8"/><circle cx="15" cy="5.5" r="1.8"/>',
  libro: '<path d="M4 5.5C6.5 4 9.5 4 12 6c2.5-2 5.5-2 8-.5V19c-2.5-1.5-5.5-1.5-8 .5-2.5-2-5.5-2-8-.5z"/><path d="M12 6v13.5"/>',
  pesa: '<path d="M7 7v10M17 7v10M4 9.5v5M20 9.5v5M7 12h10"/>',
  camiseta: '<path d="M8.5 4 4 6.5l2 4 2-1V20h8V9.5l2 1 2-4L15.5 4c-.5 1.5-1.8 2.5-3.5 2.5S9 5.5 8.5 4z"/>',
  cafe: '<path d="M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5z"/><path d="M16 10.5h1.5a2.5 2.5 0 0 1 0 5H16M9 3.5v2.5M12.5 3.5v2.5"/>',
  portatil: '<rect x="5" y="5" width="14" height="10" rx="1.5"/><path d="M3 19h18l-2-4H5z"/>',
  corazon: '<path d="M12 20s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.4 4.3 4.3 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10z"/>',
  "llave-inglesa": '<path d="M14.5 4a4.5 4.5 0 0 0-4.2 6.1L4 16.4 7.6 20l6.3-6.3A4.5 4.5 0 0 0 20 9.5l-2.8 2.8-3-.5-.5-3L16.5 6A4.5 4.5 0 0 0 14.5 4z"/>',
  avion: '<path d="M21 4 3 11l6.5 2.5L12 20l3-5.5"/><path d="M21 4 9.5 13.5"/>',
  mando: '<path d="M7 8h10a4 4 0 0 1 4 4.5l-.6 3.6a2.3 2.3 0 0 1-4 1.1L14.5 15h-5l-1.9 2.2a2.3 2.3 0 0 1-4-1.1L3 12.5A4 4 0 0 1 7 8z"/><path d="M8 10.5v3M6.5 12h3"/><circle cx="16" cy="11" r=".6"/><circle cx="17.5" cy="13" r=".6"/>',
  "t-inicio": '<path d="M4 11 12 4l8 7v9h-5v-6h-6v6H4z"/>',
  "t-clasificar": '<rect x="5" y="8" width="14" height="12" rx="2"/><path d="M7.5 5h9M10 2.5h4"/>',
  "t-historial": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  "t-personas": '<circle cx="9" cy="8.5" r="3.2"/><path d="M3 20c.5-3.5 3-5.5 6-5.5s5.5 2 6 5.5"/><path d="M15.5 5.6a3 3 0 0 1 0 5.8M17.5 14.8c1.9.7 3.2 2.4 3.5 5.2"/>',
  "t-ajustes": '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
  banco: '<path d="M3 9.5 12 4l9 5.5M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 20h18"/>',
  "persona-mas": '<circle cx="9.5" cy="8" r="3.5"/><path d="M3 20c.6-3.8 3.1-6 6.5-6s5.9 2.2 6.5 6"/><path d="M19 8v6M16 11h6"/>',
  ajustar: '<path d="M12 4v16M8 20h8M4 7h16"/><path d="M6 7 3 13.5a3 3 0 0 0 6 0zM18 7l-3 6.5a3 3 0 0 0 6 0z"/>',
  devolucion: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
  izq: '<path d="M15 5l-7 7 7 7"/>',
  der: '<path d="M9 5l7 7-7 7"/>',
  abajo: '<path d="M6 9l6 6 6-6"/>',
};

/** Los iconos que se pueden elegir para una categoría, en el orden del selector (paso 6b-2). */
export const CATEGORY_ICONS = [
  "super", "comer-fuera", "ocio", "coche", "transporte", "piso", "viajes", "regalos", "suscripciones", "compras",
  "salud", "otros", "nomina", "alquiler", "otros-ingresos", "huella", "libro", "pesa", "camiseta", "cafe",
  "portatil", "corazon", "llave-inglesa", "avion", "mando",
];

export const hasIcon = (name: string): boolean => name in PATHS;

export function Icon({ name, size = 20 }: { name: string; size?: number }) {
  const d = PATHS[name] ?? PATHS.otros;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      dangerouslySetInnerHTML={{ __html: d }}
    />
  );
}
