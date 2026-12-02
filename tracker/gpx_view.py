import gpxpy
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import status

class ParseGPXView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classrs = (MultiPartParser, FormParser)

    def post(self, request) :
        gpx_file = request.FILES.get('file')
        if not gpx_file:
            return Response({"error": "File .gpx belum dipilih."}, status=status.HTTP_400_BAD_REQUEST)
        if not gpx_file.name.lower().endswith('.gpx'):
            return Response({"error": "Format file harus .gpx."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            content = gpx_file.read().decode('utf-8')
            gpx = gpxpy.parse(content)

            distance_meters = gpx.length_3d() or gpx.length_2d() or 0 
            distance_km = round(distance_meters / 1000, 2)

            moving_data = gpx.get_moving_data()
            duration_seconds = moving_data.moving_time if moving_data and moving_data.moving_time else (gpx.get_duration() or 0)
            duration_minutes = max(round(duration_seconds / 60), 1) if duration_seconds > 0 else 0

            start_time, _ = gpx.get_time_bounds()
            activity_date = start_time.date().isoformat() if start_time else None
            track_name = gpx.tracks[0].name.strip() if (gpx.tracks and gpx.tracks[0].name) else "Jogging / Lari"

            weight = float(getattr(request.user.profile, 'weight', 0) or 65)
            estimated_calories = (
                round(weight * distance_km * 1.036)
                if distance_km > 0
                else duration_minutes * 10
            )

            return Response({
                "name": track_name[:100],
                "date": activity_date,
                "distance_km": distance_km,
                "duration_minutes": duration_minutes,
                "estimated_calories": estimated_calories,
            })
        except Exception:
            return Response(
                {"error": "File .gpx rusak atau tidak dapat dibaca."},
                status=status.HTTP_400_BAD_REQUEST,
            )