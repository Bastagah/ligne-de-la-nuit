-- Ajout du joueur Caps (le code n'est pas stocké, seulement son empreinte)
insert into players (name, pin_hash) values ('Caps', '9a3881ae7eef00ad72a023f91876b83973ff4527f9b6c9a9b3f42cb06aae363c') on conflict (name) do nothing;
