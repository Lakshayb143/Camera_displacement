from tkinter import N
import cv2
import numpy as np

def draw_static_rois(input_path, output_path, rois, output_fps=20.0):
    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        print(f"Error opening video: {input_path}")
        return

    # Get frame width, height for VideoWriter
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fourcc = cv2.VideoWriter_fourcc(*"XVID")
    out = cv2.VideoWriter(output_path, fourcc, output_fps, (w, h))

    while True:
        ret, frame = cap.read()
        if not ret:
            print("End of video or error")
            break

        # Draw each ROI polygon on frame in green
        for points in rois:
            pts = points.astype(int)
            cv2.polylines(frame, [pts], isClosed=True, color=(0, 255, 0), thickness=2)

        cv2.imshow("Static ROI Overlay", frame)
        out.write(frame)

        key = cv2.waitKey(30) & 0xFF
        if key == ord('q') or key == 27:  # Quit on 'q' or ESC
            break

    cap.release()
    out.release()
    cv2.destroyAllWindows()
    print(f"Output saved to {output_path}")

if __name__ == "__main__":
    # Define your static ROIs here (example polygons)
    rois = [
        np.array([[526, 459], [529, 327], [649, 353], [730, 457]], dtype=np.float32)
    ]

    input_video = "4.mp4"         # Change to your input video path
    output_video = "static_roi_output.avi"  # Output file to save

    draw_static_rois(input_video, output_video, rois)
