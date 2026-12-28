/// A colour and how it shines. Matches `Coat` in the service's `build.py`.
class Coat {
  const Coat(this.hex, [this.finish = 'gloss']);

  static const finishes = ['gloss', 'metallic', 'satin', 'matte', 'chrome'];

  /// "#RRGGBB"
  final String hex;
  final String finish;

  static Coat? fromJson(Object? json) =>
      json is Map ? Coat(json['hex'] as String, json['finish'] as String? ?? 'gloss') : null;

  Map<String, dynamic> toJson() => {'hex': hex, 'finish': finish};

  @override
  bool operator ==(Object other) => other is Coat && other.hex == hex && other.finish == finish;
  @override
  int get hashCode => Object.hash(hex, finish);
}

/// Everything that makes a person's car different from the base model.
/// Null means "as the base model has it". This is what gets saved for a car.
class BuildSpec {
  const BuildSpec({this.paint, this.rims, this.tint, this.carbonHood = false, this.addons = const {}});

  final Coat? paint;
  final Coat? rims;

  /// Percent of light the windows block.
  final int? tint;
  final bool carbonHood;

  /// Add-on type to id, such as `spoiler: spoiler_gt_wing`. One of each type.
  final Map<String, String> addons;

  /// The type is the first word of every add-on id, in the form the service uses.
  static const _types = {
    'spoiler': 'spoiler',
    'splitter': 'splitter',
    'skirts': 'skirts',
    'wheels': 'wheels',
  };

  static BuildSpec? fromJson(Object? json) {
    if (json is! Map) return null;
    return BuildSpec(
      paint: Coat.fromJson(json['paint']),
      rims: Coat.fromJson(json['rims']),
      tint: (json['tint'] as num?)?.toInt(),
      carbonHood: json['carbon_hood'] as bool? ?? false,
      addons: {
        for (final id in (json['addons'] as List? ?? const []).cast<String>())
          _types[id.split('_').first] ?? id: id,
      },
    );
  }

  Map<String, dynamic> toJson() => {
        'paint': paint?.toJson(),
        'rims': rims?.toJson(),
        'tint': tint,
        'carbon_hood': carbonHood,
        'addons': addons.values.toList()..sort(),
      };

  BuildSpec copyWith({Coat? paint, Coat? rims, int? tint, bool? carbonHood, Map<String, String>? addons}) =>
      BuildSpec(
        paint: paint ?? this.paint,
        rims: rims ?? this.rims,
        tint: tint ?? this.tint,
        carbonHood: carbonHood ?? this.carbonHood,
        addons: addons ?? this.addons,
      );

  /// Pass null to remove the add-on of this type.
  BuildSpec withAddon(String type, String? id) =>
      copyWith(addons: {...addons}..remove(type)..addAll({type: ?id}));

  /// Colour changes happen instantly in the viewer. A change of shape, or going
  /// back to the base model's own colour, needs a new file from the service.
  bool needsNewFile(BuildSpec from) =>
      from.carbonHood != carbonHood ||
      from.addons.length != addons.length ||
      addons.entries.any((e) => from.addons[e.key] != e.value) ||
      (paint == null && from.paint != null) ||
      (rims == null && from.rims != null) ||
      (tint == null && from.tint != null);
}
