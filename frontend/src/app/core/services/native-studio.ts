import type { AndroidUpdate } from './android-updates';
import { Capacitor, registerPlugin } from '@capacitor/core';

interface NativeStudioPlugin { checkUpdate(options:{url:string}):Promise<AndroidUpdate>; openUpdate(options:{url:string;sha256:string}):Promise<void>; openServer(options: {url: string; section?:'info'}): Promise<void>; keepAwake(options:{enabled:boolean}):Promise<void>; feedback(options:{long:boolean}):Promise<void>; }
export const NativeStudio = registerPlugin<NativeStudioPlugin>('NativeStudio');
export const isAndroidApp = () => Capacitor.isNativePlatform() && Capacitor.getPlatform() === 'android';

/** Only a user-selected HTTPS origin, never an arbitrary route or embedded credentials. */
export function serverOrigin(input: string): string {
  const url = new URL(input.trim());
  if (url.protocol !== 'https:' || !url.hostname || url.username || url.password ||
      url.pathname !== '/' || url.search || url.hash || url.hostname === 'localhost') {
    throw Error('Inserisci l’indirizzo HTTPS del server, senza percorsi o credenziali.');
  }
  return url.origin;
}
