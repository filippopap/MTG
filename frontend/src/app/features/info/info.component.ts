import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
import { VERSION } from '@core/config/version';

@Component({
  selector:'studio-info',
  standalone:true,
  imports:[FormsModule],
  templateUrl:'./info.component.html',
  styleUrl:'./info.component.css'
})
export class Info {
  readonly ui=inject(Studio);
  readonly version=VERSION;
  readonly availability=signal<'checking'|'available'|'unavailable'>('checking');
  readonly sending=signal(false);
  readonly reading=signal(false);
  readonly result=signal('');
  readonly failed=signal(false);
  title='';
  description='';
  reply='';
  image='';
  imageName='';
  private imageGeneration=0;
  constructor(){void this.checkAvailability();}
  async checkAvailability(){
    this.availability.set('checking');
    try{const response=await this.ui.api('/bug-report');this.availability.set(response.available?'available':'unavailable');}
    catch{this.availability.set('unavailable');}
  }
  async chooseImage(event:Event){
    const input=event.target as HTMLInputElement,file=input.files?.[0],generation=++this.imageGeneration;
    this.image='';this.imageName='';this.reading.set(false);this.result.set('');
    if(!file)return;
    if(file.size>3*1024*1024||!['image/png','image/jpeg','image/webp'].includes(file.type)){
      this.failed.set(true);this.result.set('Seleziona un’immagine PNG, JPEG o WebP fino a 3 MB.');input.value='';return;
    }
    this.reading.set(true);
    try{
      const data=await new Promise<string>((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result));reader.onerror=()=>reject(Error('File non leggibile'));reader.readAsDataURL(file);});
      if(generation!==this.imageGeneration)return;
      this.image=data;this.imageName=file.name;
    }catch{if(generation===this.imageGeneration){this.failed.set(true);this.result.set('Impossibile leggere l’immagine.');}}
    finally{if(generation===this.imageGeneration)this.reading.set(false);}
  }
  removeImage(input:HTMLInputElement){this.imageGeneration++;this.image='';this.imageName='';input.value='';this.reading.set(false);}
  async submit(input:HTMLInputElement){
    if(this.sending()||this.reading()||this.availability()!=='available')return;
    this.sending.set(true);this.result.set('');this.failed.set(false);
    try{
      await this.ui.api('/bug-report','POST',{title:this.title.trim(),description:this.description.trim(),reply:this.reply.trim(),image:this.image});
      this.title='';this.description='';this.reply='';this.removeImage(input);
      this.result.set('Segnalazione inviata. Grazie!');
    }catch(error:any){this.failed.set(true);this.result.set(error?.message||'Invio non riuscito. Riprova.');}
    finally{this.sending.set(false);}
  }
}
