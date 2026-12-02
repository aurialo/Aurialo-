# Director creativo: cómo producir lo aprobado (se lanza a mano: «ponte con lo aprobado»)

1. `python3 scripts/director_sync.py pendientes` → encargos con `encargo: "Pendiente"`. Si no hay, terminar.
2. Respetar las reglas creativas de `config.js` (sin Ozempic; no decir la marca; GLP-1: «compras uno y te llevas dos gratis»; Drenaje: «oferta 2+1 gratis»; solo «30 días para devolverlo»; evitar «fortuna» y «1+2» en voz; hablar a mujeres de +45/50; no inventar datos).
3. Marcar en curso: `{"encargo": "Produciendo", "estado": "Producción"}` con `director_sync.py guardar <id> /tmp/r.json`.
4. Un guion por variación (hook de 3 s + cuerpo 25–40 s + oferta y llamada a la acción) y el copy para Meta (texto principal + titular ≤ 40 caracteres).
5. Con avatar (`avatarGroupId`): HeyGen → `list_avatar_looks(groupId)` → primera look → `get_video_voice_capabilities` (voz `vozId` o la del avatar) → `create_video_from_avatar` (9:16, guion literal, título = nombre del creativo `Angulo_IdentVarN_PRODUCTO`) → `get_video` hasta completar. Solo el avatar elegido. Reintentar una vez si falla.
6. Guardar: `{"encargo": "Hecho"|"Error", "estado": "Listo"|"Guion", "guionFinal", "copy", "titular", "videos": [{"nombre","hook","videoId","url"}], "error", "producidoEn"}`.
7. Avisar a Cristian con los enlaces: quedan en Director creativo → Pipeline → Listo para que los suba a Meta.
