import { Component } from '@angular/core';

/** The real Practice component lives in the root shell and is never detached by routing. */
@Component({
  selector: 'studio-practice-route',
  standalone: true,
  templateUrl: './practice-route.component.html'
})
export class PracticeRoute {}
