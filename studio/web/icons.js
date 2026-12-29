const paths={
 plus:'M12 5v14M5 12h14',
 back:'m14 6-6 6 6 6',
 next:'m9 6 6 6-6 6',
 arrow:'M4 12h16m-6-6 6 6-6 6',
 down:'m6 9 6 6 6-6',
 user:'M5 21v-2a7 5 0 0 1 14 0v2M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
 box:'m3 7 9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10m-4-18 9 5',
 body:'M9 3h6l1 3 5 2-2 5-3-1-1 4 1 5H8l1-5-1-4-3 1-2-5 5-2 1-3zM8 6q4 6 8 0',
 hanger:'M9.5 6a2.5 2.5 0 1 1 4 2c-1 .7-1.5 1-1.5 2.6l-9.2 5.6A1.5 1.5 0 0 0 3.6 19h16.8a1.5 1.5 0 0 0 .8-2.8L12 10.6',
 adjust:'M3 6h5m4 0h9M3 17h11m4 0h3M12 6a2 2 0 1 0-4 0 2 2 0 0 0 4 0m6 11a2 2 0 1 0-4 0 2 2 0 0 0 4 0',
 clock:'M3 11a9 9 0 1 1 2 7M3 5v6h5M12 7v5l3 2',
 gallery:'M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM3 17l5-5 4 4 3-3 6 6M17 8a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
 help:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0M9.4 9a2.7 2.7 0 1 1 4.2 2.2c-1.3.9-1.6 1.3-1.6 2.7M12 17h.01',
 upload:'M12 16V3m-5 5 5-5 5 5M3.5 15.5v2.8q0 2.7 2.7 2.7h11.6q2.7 0 2.7-2.7v-2.8',
 download:'M12 3v13m-5-5 5 5 5-5M3.5 15.5v2.8q0 2.7 2.7 2.7h11.6q2.7 0 2.7-2.7v-2.8',
 text:'M5 20l4-1L21 7l-4-4L5 15l-1 5h1Zm9-14 4 4M3 4h7M3 9h3',
 copy:'M9 8h10q2 0 2 2v10q0 1-2 1H9q-1 0-1-1V10q0-2 1-2zM15 5V4q0-1-1-1H4q-1 0-1 1v10q0 1 1 1h1',
 check:'m4 13 5 5L20 6',
 close:'m6 6 12 12M6 18 18 6',
 info:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0M12 11v6M12 7h.01',
 fold:'M3 6V4a1 1 0 0 1 1-1h5l2 3h9q1 0 1 1v12q0 1-1 1H4q-1 0-1-1ZM3 9h18',
 tray:'M3 4h18v4H3zM5 8v12h14V8m-9 4h4',
 turn:'M9 6c-6 1-9 5-5 9 4 4 14 4 17-1 2-4-2-7-7-8m3-3-3 3 3 3',
 enlarge:'M3 9V3h6M15 3h6v6M3 15v6h6m6 0h6v-6',
 bell:'M12 3c-6 0-6 5-6 8s-1 4-2 6h16c-1-2-2-3-2-6s0-8-6-8Zm-2 17a3 3 0 0 0 4 0'
}
export function icon(name,size=18){
 return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]||paths.box}"/></svg>`
}
