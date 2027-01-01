export interface AndroidRelease {
  available:boolean; appId?:string; version?:string; versionCode?:number;
  sha256?:string; size?:number; certSha256?:string;
}
export interface AndroidUpdate extends AndroidRelease {updateAvailable:boolean; signatureMatches:boolean; installedVersion:string;}
export function apkPath(release: AndroidRelease):string {
  if(!release.available||release.appId!=='it.mtgdeckstudio.app'||!release.sha256||!/^[a-f0-9]{64}$/.test(release.sha256))return '';
  return '/api/android/download/'+release.sha256;
}
