import { Component, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';
import { FormsModule } from '@angular/forms';
@Component({
  selector: 'studio-login',
  standalone: true,
  imports: [FormsModule],
  templateUrl: './login.component.html',
  styles: [':host { display: contents; }']
})
export class Login {
  readonly ui = inject(Studio);
  username = '';
  remember = false;
  password = '';
  register = false;
  login() {
    this.ui.run(async () => {
      await this.ui.login(this.username, this.password, this.register, this.remember);
      this.password = '';
    });
  }
}
