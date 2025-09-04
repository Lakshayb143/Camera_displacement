import cv2

points = []
drawing = True

def mouse_callback(event, x, y, flags, param):
    global points, drawing
    if event == cv2.EVENT_LBUTTONDOWN and drawing:
        points.append((x, y))
        print(f"Point added: {(x, y)}")

def main(video_path):
    global drawing, points
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print("Error opening video stream or file")
        return

    cv2.namedWindow("Draw ROI - Press 'c' to confirm or 'r' to reset")
    cv2.setMouseCallback("Draw ROI - Press 'c' to confirm or 'r' to reset", mouse_callback)

    while True:
        ret, frame = cap.read()
        if not ret:
            print("End of video or error")
            break

        # Draw existing points and lines
        for pt in points:
            cv2.circle(frame, pt, 5, (0, 255, 0), -1)
        if len(points) > 1:
            cv2.polylines(frame, [np.array(points)], False, (0, 255, 0), 2)

        cv2.imshow("Draw ROI - Press 'c' to confirm or 'r' to reset", frame)
        key = cv2.waitKey(30) & 0xFF

        if key == ord('c'):  # Confirm polygon completion
            drawing = False
            if len(points) > 2:
                cv2.polylines(frame, [np.array(points)], True, (0, 0, 255), 2)
                cv2.imshow("Draw ROI - Press 'c' to confirm or 'r' to reset", frame)
                print("\nPolygon ROI points:")
                print(points)
            else:
                print("Need at least 3 points to form a polygon")
            # Wait here before exit to view polygon
            print("Press any key to exit...")
            cv2.waitKey(0)
            break
        elif key == ord('r'):  # Reset points
            points = []
            drawing = True
            print("Points reset")
        elif key == 27:  # ESC key to exit without confirm
            break

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    import sys
    import numpy as np

    if len(sys.argv) < 2:
        print("Usage: python draw_roi.py path_to_video")
    else:
        main(sys.argv[1])
