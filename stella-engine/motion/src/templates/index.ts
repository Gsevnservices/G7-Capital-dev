// The templates, with their hold frames and lengths, in one place.
import type {FC} from 'react';
import type {Hold} from '../lib/product';
import type {Props, Template} from '../lib/types';
import * as N from './Cinematic';
import * as C from './Collection';
import * as H from './HookReveal';
import * as O from './OfferBlast';

export const COMPONENTS: Record<Template, FC<Props>> = {HookReveal: H.HookReveal, Collection: C.Collection, OfferBlast: O.OfferBlast, Cinematic: N.Cinematic};
export const HOLD_FRAMES: Record<Template, (p: Props) => Hold[]> = {HookReveal: H.HOLD_FRAMES, Collection: C.HOLD_FRAMES, OfferBlast: O.HOLD_FRAMES, Cinematic: N.HOLD_FRAMES};
export const DURATION: Record<Template, (p: Props) => number> = {HookReveal: H.DURATION, Collection: C.DURATION, OfferBlast: O.DURATION, Cinematic: N.DURATION};
