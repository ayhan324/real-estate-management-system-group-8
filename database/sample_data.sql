-- The development fixture is loaded into a newly initialized database.
INSERT INTO owners (first_name, last_name, phone, email) VALUES
('Aylin', 'Demir', '0555 010 1001', 'aylin.demir@example.test'),
('Kerem', 'Kaya', '0555 010 1002', 'kerem.kaya@example.test'),
('Selin', 'Arslan', '0555 010 1003', 'selin.arslan@example.test'),
('Deniz', 'Yilmaz', '0555 010 1004', 'deniz.yilmaz@example.test'),
('Mert', 'Aydin', '0555 010 1005', 'mert.aydin@example.test');

INSERT INTO tenants (first_name, last_name, phone, email) VALUES
('Elif', 'Celik', '0555 010 2001', 'elif.celik@example.test'),
('Emre', 'Kurt', '0555 010 2002', 'emre.kurt@example.test'),
('Ece', 'Sahin', '0555 010 2003', 'ece.sahin@example.test'),
('Can', 'Toprak', '0555 010 2004', 'can.toprak@example.test'),
('Duru', 'Aksoy', '0555 010 2005', 'duru.aksoy@example.test');

INSERT INTO properties
    (owner_id, address, city, district, property_type, area_m2, room_count, monthly_rent, description)
VALUES
(1, 'Atolye Street 14, Unit 6', 'Ankara', 'Cankaya', 'Apartment', 112, 3, 28500, 'Bright corner apartment with a balcony and covered parking.'),
(2, 'Meridian Avenue 8, Suite 4', 'Istanbul', 'Kadikoy', 'Office', 134, 4, 42500, 'Open-plan office with two meeting rooms and fiber internet.'),
(1, 'Olive Lane 27', 'Izmir', 'Urla', 'House', 184, 5, 46000, 'Detached house with a fenced garden and an enclosed garage.'),
(3, 'Pera Walk 31, Ground Floor', 'Istanbul', 'Beyoglu', 'Shop', 82, 2, 35500, 'Street-level retail space with a wide storefront and storage.'),
(4, 'Koru Street 11, Unit 8', 'Ankara', 'Yenimahalle', 'Apartment', 95, 3, 22500, 'Quiet apartment near neighborhood services and transit.'),
(2, 'Marina Avenue 6, Unit 2', 'Izmir', 'Karsiyaka', 'Apartment', 104, 3, 29000, 'Two balconies, an elevator and a shared courtyard.'),
(3, 'Atlas Plaza 3, Suite 10', 'Ankara', 'Cankaya', 'Office', 147, 5, 39500, 'Accessible office suite with reception and secure entry.'),
(4, 'Linden Lane 19', 'Istanbul', 'Sariyer', 'House', 210, 6, 59000, 'Two-storey house with a private garden and a separate study.');

INSERT INTO leases (property_id, tenant_id, start_date, end_date, monthly_rent, deposit) VALUES
(1, 1, CURRENT_DATE - 65, CURRENT_DATE + 300, 27500, 55000),
(2, 2, CURRENT_DATE - 93, CURRENT_DATE + 272, 41000, 82000),
(3, 3, CURRENT_DATE - 33, CURRENT_DATE + 332, 45000, 90000),
(4, 4, CURRENT_DATE - 390, CURRENT_DATE - 25, 32000, 64000),
(5, 5, CURRENT_DATE + 12, CURRENT_DATE + 377, 22500, 45000);

INSERT INTO payments (lease_id, amount, due_date, payment_date, payment_method) VALUES
(1, 27500, CURRENT_DATE - 65, CURRENT_DATE - 65, 'Bank Transfer'),
(1, 27500, CURRENT_DATE - 35, CURRENT_DATE - 33, 'Bank Transfer'),
(1, 27500, CURRENT_DATE - 5, NULL, NULL),
(2, 41000, CURRENT_DATE - 63, CURRENT_DATE - 63, 'Credit Card'),
(2, 41000, CURRENT_DATE - 33, CURRENT_DATE - 34, 'Bank Transfer'),
(2, 41000, CURRENT_DATE - 3, NULL, NULL),
(3, 45000, CURRENT_DATE - 33, CURRENT_DATE - 32, 'Cash'),
(3, 45000, CURRENT_DATE + 2, NULL, NULL),
(4, 32000, CURRENT_DATE - 55, CURRENT_DATE - 54, 'Bank Transfer'),
(5, 22500, CURRENT_DATE + 12, NULL, NULL);

INSERT INTO maintenance (property_id, description, request_date, completion_date, cost, priority, status) VALUES
(4, 'Investigate water ingress around the front window.', CURRENT_DATE - 1, NULL, 4500, 'High', 'In Progress'),
(1, 'Replace the kitchen faucet cartridge.', CURRENT_DATE - 3, NULL, 1200, 'Medium', 'In Progress'),
(6, 'Schedule preventative elevator service.', CURRENT_DATE - 2, NULL, 0, 'Low', 'Pending'),
(7, 'Check the intermittent heating controls.', CURRENT_DATE - 4, NULL, 0, 'High', 'Pending'),
(8, 'Repaint the garden fence and replace two damaged boards.', CURRENT_DATE - 14, CURRENT_DATE - 9, 6800, 'Medium', 'Completed');

-- Fictional development accounts, stored as Werkzeug scrypt hashes.
INSERT INTO app_users (username, email, password_hash, role) VALUES
('admin', 'admin@example.test', 'scrypt:32768:8:1$WsBqcoVzpFlPwWDw$f810403b48f820469ecc2bf33dc83576eee5cfa65a385c38b267de2d8abc5af272e38d635d8cead326d51c1b461ad7764c192aef731b304359bfc9d41e893f3f', 'admin'),
('viewer1', 'viewer1@example.test', 'scrypt:32768:8:1$nlFyVlvucj89Jp63$10ac2e55e3a06ef269604e4ffa97d378ba419decdeb8b7c08c3632ee9163bb8ed4dc625d642dc11f4ef4559418daa9138a3c2221c794754be1ba08f3bb4003d7', 'user'),
('viewer2', 'viewer2@example.test', 'scrypt:32768:8:1$ldHSJQsh6F2Yr9L3$484fa40100647cb378e9c3e0737c2e29446f4779a67ac38920c28e1afbb9d3aa15bd48331a546ab6b91170e2a99fa516aa9b887155a311b46872c701421f0989', 'user');
