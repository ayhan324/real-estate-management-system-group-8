-- Refresh the original demo fixture in an existing volume.
-- Match the original values so user-created contacts and addresses are preserved.
BEGIN;

UPDATE owners AS contact
SET first_name = 'Demo',
    last_name = fixture.last_name,
    phone = fixture.phone,
    email = fixture.email
FROM (VALUES
('Aylin', 'Demir', '0555 010 1001', 'aylin.demir@example.test', 'Owner 01', 'DEMO-OWNER-01', 'owner-01@demo.invalid'),
('Kerem', 'Kaya', '0555 010 1002', 'kerem.kaya@example.test', 'Owner 02', 'DEMO-OWNER-02', 'owner-02@demo.invalid'),
('Selin', 'Arslan', '0555 010 1003', 'selin.arslan@example.test', 'Owner 03', 'DEMO-OWNER-03', 'owner-03@demo.invalid'),
('Deniz', 'Yilmaz', '0555 010 1004', 'deniz.yilmaz@example.test', 'Owner 04', 'DEMO-OWNER-04', 'owner-04@demo.invalid'),
('Mert', 'Aydin', '0555 010 1005', 'mert.aydin@example.test', 'Owner 05', 'DEMO-OWNER-05', 'owner-05@demo.invalid')
) AS fixture(old_first_name, old_last_name, old_phone, old_email, last_name, phone, email)
WHERE (contact.first_name, contact.last_name, contact.phone, contact.email) =
      (fixture.old_first_name, fixture.old_last_name, fixture.old_phone, fixture.old_email);

UPDATE tenants AS contact
SET first_name = 'Demo',
    last_name = fixture.last_name,
    phone = fixture.phone,
    email = fixture.email
FROM (VALUES
('Elif', 'Celik', '0555 010 2001', 'elif.celik@example.test', 'Tenant 01', 'DEMO-TENANT-01', 'tenant-01@demo.invalid'),
('Emre', 'Kurt', '0555 010 2002', 'emre.kurt@example.test', 'Tenant 02', 'DEMO-TENANT-02', 'tenant-02@demo.invalid'),
('Ece', 'Sahin', '0555 010 2003', 'ece.sahin@example.test', 'Tenant 03', 'DEMO-TENANT-03', 'tenant-03@demo.invalid'),
('Can', 'Toprak', '0555 010 2004', 'can.toprak@example.test', 'Tenant 04', 'DEMO-TENANT-04', 'tenant-04@demo.invalid'),
('Duru', 'Aksoy', '0555 010 2005', 'duru.aksoy@example.test', 'Tenant 05', 'DEMO-TENANT-05', 'tenant-05@demo.invalid')
) AS fixture(old_first_name, old_last_name, old_phone, old_email, last_name, phone, email)
WHERE (contact.first_name, contact.last_name, contact.phone, contact.email) =
      (fixture.old_first_name, fixture.old_last_name, fixture.old_phone, fixture.old_email);

-- Keep an image already set by an administrator.
UPDATE properties AS property
SET address = fixture.address,
    image_url = coalesce(nullif(property.image_url, ''), fixture.image_url)
FROM (VALUES
(1, 'Atolye Street 14, Unit 6', 'Ankara', 'Cankaya', 'Demo Residential Block A, Unit 6', '/static/images/demo/ankara-block-a-apartment.webp'),
(2, 'Meridian Avenue 8, Suite 4', 'Istanbul', 'Kadikoy', 'Demo Office Center B, Suite 4', '/static/images/demo/istanbul-center-b-office.webp'),
(3, 'Olive Lane 27', 'Izmir', 'Urla', 'Demo Garden House C', '/static/images/demo/izmir-garden-house-c.webp'),
(4, 'Pera Walk 31, Ground Floor', 'Istanbul', 'Beyoglu', 'Demo Retail Block D, Ground Floor', '/static/images/demo/istanbul-block-d-shop.webp'),
(5, 'Koru Street 11, Unit 8', 'Ankara', 'Yenimahalle', 'Demo Residential Block E, Unit 8', '/static/images/demo/ankara-block-e-apartment.webp'),
(6, 'Marina Avenue 6, Unit 2', 'Izmir', 'Karsiyaka', 'Demo Coastal Residence F, Unit 2', '/static/images/demo/izmir-residence-f-apartment.webp'),
(7, 'Atlas Plaza 3, Suite 10', 'Ankara', 'Cankaya', 'Demo Office Center G, Suite 10', '/static/images/demo/ankara-center-g-office.webp'),
(8, 'Linden Lane 19', 'Istanbul', 'Sariyer', 'Demo Hillside House H', '/static/images/demo/istanbul-hillside-house-h.webp')
) AS fixture(property_id, old_address, city, district, address, image_url)
WHERE (property.property_id, property.address, property.city, property.district) =
      (fixture.property_id, fixture.old_address, fixture.city, fixture.district);

UPDATE app_users
SET email = username || '@demo.invalid'
WHERE username IN ('admin', 'viewer1', 'viewer2')
  AND email = username || '@example.test';

COMMIT;
