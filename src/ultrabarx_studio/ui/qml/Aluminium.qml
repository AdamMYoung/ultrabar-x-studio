import QtQuick

// The module housing material, shared by the bar preview and the scene thumbnails.
Rectangle {
    gradient: Gradient {
        GradientStop { position: 0.0; color: "#e3e5e9" }
        GradientStop { position: 0.55; color: "#b6bac1" }
        GradientStop { position: 1.0; color: "#9a9ea6" }
    }
}
