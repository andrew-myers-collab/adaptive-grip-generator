// Adaptive grip generator. OpenSCAD 2021.01. Not a medical device.
// A printable grip with a socket for a round or flat tool shank.
// Axes: grip axis along +Z. The socket opens at z = 0. All lengths in mm.
// Use grip.py to validate a set before you render it.

grip_shape = "contoured";   // [cylinder, bulb, contoured]
grip_diameter = 32;         // outer diameter at the widest point
grip_length = 100;          // overall length
finger_groove_count = 4;    // contoured only
groove_depth = 1.5;         // contoured only
bulb_ratio = 1.2;           // bulb only: center diameter / end diameter
shank_shape = "flat";       // [round, flat]
shank_diameter = 8;         // round only
shank_width = 12;           // flat only
shank_thickness = 3;        // flat only
shank_clearance = 0.3;      // added to each side of the socket
socket_depth = 60;          // socket length from z = 0
end_cap = "closed";         // [open, closed]
facets = 64;                // $fn
socket_angle = 0;           // [0:25] socket tilt about Y, degrees, pivot at the mouth
weight_pocket_diameter = 0; // 0 = no pocket, else 8..20
weight_pocket_depth = 0;    // [0:40] pocket depth from the top (z = L)

$fn = facets;

cham = 1;                   // 45 degree chamfer at both ends
R = grip_diameter / 2;
r_end = R / bulb_ratio;
torus_minor = 6;            // finger groove tube radius

// Outer radius of the body at height z.
// sin() takes degrees, so pi * z / L becomes 180 * z / L.
function outer_r(z) = grip_shape == "bulb"
    ? r_end + (R - r_end) * sin(180 * z / grip_length)
    : R;

// The bulb curve uses 40 points. The straight shapes need only 2.
npts = grip_shape == "bulb" ? 40 : 2;
function zs(i) = cham + (grip_length - 2 * cham) * i / (npts - 1);

// Half profile for rotate_extrude, with chamfers at z = 0 and z = L.
function profile() = concat(
    [[0, 0], [outer_r(cham) - cham, 0]],
    [for (i = [0 : npts - 1]) [outer_r(zs(i)), zs(i)]],
    [[outer_r(grip_length - cham) - cham, grip_length], [0, grip_length]]
);

module body() {
    rotate_extrude() polygon(profile());
}

// Finger grooves: tori cut on the +X side only.
module groove_cutters() {
    pitch = (grip_length - 20) / finger_groove_count;
    for (i = [0 : finger_groove_count - 1])
        intersection() {
            translate([0, 0, 10 + pitch / 2 + i * pitch])
                rotate_extrude()
                    translate([R - groove_depth + torus_minor, 0])
                        circle(r = torus_minor, $fn = 32);
            // Half space x > 0.
            translate([0, -R - 20, -1])
                cube([R + 20, 2 * R + 40, grip_length + 2]);
        }
}

// Socket from below z = 0. An open end cap runs it through the top.
// socket_angle tilts it about Y around (0, 0, 0). The 20 mm lead below
// z = 0 keeps the mouth open when the socket is tilted.
lead = 20;
module socket() {
    top = end_cap == "open" ? grip_length + 0.01 : socket_depth;
    rotate([0, socket_angle, 0])
    translate([0, 0, -lead])
        linear_extrude(height = top + lead) {
            if (shank_shape == "round")
                circle(d = shank_diameter + 2 * shank_clearance);
            else
                square([shank_width + 2 * shank_clearance,
                        shank_thickness + 2 * shank_clearance], center = true);
        }
}

// Weight pocket: a cylinder that opens at z = L. The user seals it.
module weight_pocket() {
    translate([0, 0, grip_length - weight_pocket_depth])
        cylinder(d = weight_pocket_diameter, h = weight_pocket_depth + 1);
}

difference() {
    body();
    if (grip_shape == "contoured" && finger_groove_count > 0)
        groove_cutters();
    socket();
    if (weight_pocket_diameter > 0 && weight_pocket_depth > 0)
        weight_pocket();
}
