import { Injectable } from '@angular/core';
import { ActivatedRouteSnapshot, BaseRouteReuseStrategy } from '@angular/router';

/** Editor-local selection must not leak from one deck to a different deck ID. */
@Injectable()
export class StudioRouteReuseStrategy extends BaseRouteReuseStrategy {
  override shouldReuseRoute(future: ActivatedRouteSnapshot, current: ActivatedRouteSnapshot): boolean {
    if (future.data['page'] === 'editor' && future.paramMap.get('id') !== current.paramMap.get('id')) {
      return false;
    }
    return super.shouldReuseRoute(future, current);
  }
}
