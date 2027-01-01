// Prints the size and place of a Cinematic product at rest, as JSON. Usage: node scripts/place.mjs '{"w":..,"h":..,"pad":..,"item":{..}}'
import {loadTemplates} from './load.mjs';

const {restPlace} = await loadTemplates();
console.log(JSON.stringify(restPlace(JSON.parse(process.argv[2]))));
